"""Pure scheduler: imports no skyfield and does no file I/O.

Notional system · self-directed practice.

Public API
    schedule(passes, requests, stations, params)              -> Result   (S1)
    replan(base, passes, requests, stations, params)          -> Result   (S2)
    insert(base, passes, requests, stations, params, request) -> Result   (S3)

Rules (see docs/requirements.md, DD-1 to DD-4)
    - every decision is an integer comparison;
    - every sort key ends in a unique ID;
    - a contact lasts exactly min_duration_s and starts at the earliest feasible
      second inside pass, window and a free antenna gap (turnaround on both sides);
    - priority-weighted greedy may displace only strictly lower-priority contacts;
      earliest-start greedy never displaces.
"""
from .model import (Contact, Event, Params, Pass, Request, Result, Station,
                    Unfulfilled, PRIORITY_WEIGHTED, EARLIEST_START)


def _ordering(algorithm):
    if algorithm == EARLIEST_START:
        return lambda r: (r.window_start, r.priority, r.req_id)
    if algorithm == PRIORITY_WEIGHTED:
        return lambda r: (r.priority, r.window_end, r.req_id)
    raise ValueError(f"unknown algorithm: {algorithm}")


def _group(passes):
    out = {}
    for p in passes:
        out.setdefault(p.sat_id, []).append(p)
    return out


class _State:
    def __init__(self, passes, lost_passes, requests, stations, params, base_log=()):
        self.params = params
        self.preempt = params.algorithm == PRIORITY_WEIGHTED
        ov = params.turnaround_s_override
        self.ta = {s.id: (ov if ov is not None else s.turnaround_s) for s in stations}
        self.req = {r.req_id: r for r in requests}
        self.by_station = {s.id: [] for s in stations}
        self.contact = {}                     # req_id -> Contact
        self.frozen = set()                   # req_ids that must not move
        self.victims = set()                  # req_ids displaced by priority
        self.retry = []                       # displaced requests awaiting re-placement
        self.reason = {}                      # req_id -> reason code (unfulfilled)
        self.passes = _group(passes)
        self.lost = _group(lost_passes)
        self.log = list(base_log)
        self.seq = self.log[-1].seq if self.log else 0

    # ---- bookkeeping -----------------------------------------------------
    def add(self, c):
        lst = self.by_station[c.station_id]
        lst.append(c)
        lst.sort(key=lambda x: (x.start, x.req_id))
        self.contact[c.req_id] = c

    def remove(self, c):
        self.by_station[c.station_id].remove(c)
        del self.contact[c.req_id]

    def event(self, name, req, contact=None, reason=None):
        self.seq += 1
        self.log.append(Event(
            self.seq, name, req.req_id, req.sat_id,
            contact.station_id if contact else None,
            contact.start if contact else None,
            contact.end if contact else None,
            reason))

    # ---- slot search -----------------------------------------------------
    def candidates(self, req, t_min):
        out = []
        for p in self.passes.get(req.sat_id, ()):
            lo = max(p.aos, req.window_start, t_min)
            hi = min(p.los, req.window_end)
            if hi - lo >= req.min_duration_s:
                out.append((lo, hi, p.station_id))
        out.sort(key=lambda c: (c[0], c[2]))
        return out

    def first_fit(self, station_id, lo, hi, dur):
        ta = self.ta[station_id]
        s = lo
        for c in self.by_station[station_id]:
            if c.end + ta <= s:
                continue
            if s + dur + ta <= c.start:
                break
            s = c.end + ta
            if s + dur > hi:
                return None
        return s if s + dur <= hi else None

    def preempt_search(self, req, cands):
        dur = req.min_duration_s
        best = None
        for lo, hi, st in cands:
            ta = self.ta[st]
            existing = self.by_station[st]
            starts = {lo}
            starts.update(c.end + ta for c in existing if lo <= c.end + ta <= hi - dur)
            for s in sorted(starts):
                if s + dur > hi:
                    continue
                conf = [c for c in existing if c.start < s + dur + ta and c.end + ta > s]
                if not conf:
                    continue
                if any(c.req_id in self.frozen or self.req[c.req_id].priority <= req.priority
                       for c in conf):
                    continue
                key = (len(conf), s, st)
                if best is None or key < best[0]:
                    best = (key, st, s, conf)
        return best

    def place(self, req, t_min, allow_preempt):
        """Return (contact, displaced) or (None, [])."""
        cands = self.candidates(req, t_min)
        best = None
        for lo, hi, st in cands:
            s = self.first_fit(st, lo, hi, req.min_duration_s)
            if s is not None and (best is None or (s, st) < best):
                best = (s, st)
        if best is not None:
            c = Contact(req.req_id, req.sat_id, best[1], best[0], best[0] + req.min_duration_s)
            self.add(c)
            return c, []
        if allow_preempt:
            found = self.preempt_search(req, cands)
            if found is not None:
                _, st, s, conf = found
                for d in conf:
                    self.remove(d)
                c = Contact(req.req_id, req.sat_id, st, s, s + req.min_duration_s)
                self.add(c)
                return c, conf
        return None, []

    def attempt(self, req, t_min, success_event):
        contact, displaced = self.place(req, t_min, self.preempt)
        if contact is None:
            return False
        for d in sorted(displaced, key=lambda x: (x.start, x.req_id)):
            self.event("preempted", self.req[d.req_id], d, reason=f"PREEMPTED_BY:{req.req_id}")
            self.victims.add(d.req_id)
            self.retry.append(self.req[d.req_id])
        self.event(success_event, req, contact)
        return True

    def drain(self, t_min):
        while self.retry:
            self.retry.sort(key=lambda r: (r.priority, r.req_id))
            r = self.retry.pop(0)
            if not self.attempt(r, t_min, "re-placed"):
                reason = "PREEMPTED" if r.req_id in self.victims else self.fail_reason(r, t_min)
                self.reason[r.req_id] = reason
                self.event("rejected", r, reason=reason)

    # ---- reason codes ----------------------------------------------------
    def fail_reason(self, req, t_min):
        def overlaps(passes):
            return [min(p.los, req.window_end) - max(p.aos, req.window_start, t_min)
                    for p in passes.get(req.sat_id, ())]
        usable = [x for x in overlaps(self.passes) if x > 0]
        lost = [x for x in overlaps(self.lost) if x > 0]
        dur = req.min_duration_s
        if any(x >= dur for x in usable):
            return "ANTENNA_CONFLICT"
        if any(x >= dur for x in lost):
            return "STATION_OUTAGE"
        if usable or lost:
            return "PASS_TOO_SHORT"
        return "NO_PASS_IN_WINDOW"

    def result(self):
        contacts = sorted(self.contact.values(), key=lambda c: (c.start, c.station_id, c.req_id))
        unfulfilled = [Unfulfilled(rid, self.reason[rid])
                       for rid in sorted(self.req) if rid not in self.contact]
        return Result(contacts, unfulfilled, list(self.log))


def schedule(passes, requests, stations, params):
    st = _State(passes, (), requests, stations, params)
    t_min = params.horizon_start
    for r in sorted(requests, key=_ordering(params.algorithm)):
        st.event("considered", r)
        if not st.attempt(r, t_min, "placed"):
            reason = st.fail_reason(r, t_min)
            st.reason[r.req_id] = reason
            st.event("rejected", r, reason=reason)
        st.drain(t_min)
    return st.result()


def replan(base, passes, requests, stations, params):
    """S2: station params.outage_station is unavailable from params.outage_t0."""
    fs, t0 = params.outage_station, params.outage_t0
    if fs not in {s.id for s in stations}:
        raise ValueError(f"outage_station {fs!r} is not a configured station")
    if t0 is None:
        raise ValueError("outage_t0 is not set")
    healthy =[p for p in passes if p.station_id != fs]
    lost = [p for p in passes if p.station_id == fs]
    st = _State(healthy, lost, requests, stations, params, base.log)
    for u in base.unfulfilled:
        st.reason[u.req_id] = u.reason
    affected = []
    for c in base.contacts:
        if c.station_id == fs and c.end > t0:      # future or in progress: lost
            affected.append(c)
        else:
            st.add(c)
            if c.start < t0:                       # executed: frozen
                st.frozen.add(c.req_id)
    affected.sort(key=lambda c: (st.req[c.req_id].priority, c.req_id))
    for c in affected:
        st.event("preempted", st.req[c.req_id], c, reason="STATION_OUTAGE")
        st.retry.append(st.req[c.req_id])
    st.drain(t0)
    # A request unserved in the base plan keeps its code, unless the outage took the last station that could serve it.
    for u in base.unfulfilled:
        r = st.req[u.req_id]
        if u.reason != "STATION_OUTAGE" and st.fail_reason(r, t0) == "STATION_OUTAGE":
            st.reason[r.req_id] = "STATION_OUTAGE"
            st.event("rejected", r, reason="STATION_OUTAGE")
    return st.result()


def insert(base, passes, requests, stations, params, new_request):
    """S3: add new_request at params.anomaly_t to an existing plan."""
    t_a = params.anomaly_t
    st = _State(passes, (), list(requests) + [new_request], stations, params, base.log)
    for u in base.unfulfilled:
        st.reason[u.req_id] = u.reason
    for c in base.contacts:
        st.add(c)
        if c.start < t_a:
            st.frozen.add(c.req_id)
    st.event("considered", new_request)
    if not st.attempt(new_request, t_a, "placed"):
        reason = st.fail_reason(new_request, t_a)
        st.reason[new_request.req_id] = reason
        st.event("rejected", new_request, reason=reason)
    st.drain(t_a)
    return st.result()
