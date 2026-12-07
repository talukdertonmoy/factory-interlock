import { useCallback, useEffect, useMemo, useState } from 'react';

const API_BASE = (import.meta.env.VITE_API_BASE_URL || '/api').replace(/\/$/, '');
const POLL_INTERVAL = 2500;

const VEHICLE_TYPES = ['EMERGENCY', 'TRUCK', 'FORKLIFT', 'EMPLOYEE_VEHICLE'];
const EVENT_TYPES = ['VEHICLE_ARRIVED', 'VEHICLE_CLEARED'];
const HISTORY_TYPES = [
  'ALL',
  'VEHICLE_ARRIVED',
  'VEHICLE_CLEARED',
  'MANUAL_GREEN_REQUEST',
  'RETURN_TO_AUTOMATIC',
  'EMERGENCY_PREEMPT',
  'JUNCTION_CREATED',
  'CRASH_RECOVERY',
];

function pretty(value) {
  return String(value || 'UNKNOWN').replaceAll('_', ' ');
}

function readSignals(value) {
  if (!value) return {};
  if (typeof value === 'object') return value;
  try {
    return JSON.parse(value);
  } catch {
    return {};
  }
}

function formatTime(value) {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      ...(options.body ? { 'Content-Type': 'application/json' } : {}),
      ...options.headers,
    },
  });

  const raw = await response.text();
  let payload = null;
  if (raw) {
    try {
      payload = JSON.parse(raw);
    } catch {
      payload = { message: raw };
    }
  }

  if (!response.ok) {
    const detail = payload?.detail || payload?.message || `HTTP ${response.status}`;
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
  }
  return payload;
}

function SignalPill({ name, actual, desired }) {
  const signal = String(actual || 'UNKNOWN').toLowerCase();
  return (
    <div className="signal-row">
      <span className="signal-name">{name}</span>
      <span className={`light light-${signal}`} title={`Actual: ${actual || 'unknown'}`} />
      <span className="signal-actual">{actual || '—'}</span>
      <span className="signal-desired">Target <b>{desired || '—'}</b></span>
    </div>
  );
}

function SignalStack({ title, subtitle, signals, desired, kind }) {
  const order = ['NORTH', 'SOUTH', 'EAST', 'WEST'];
  return (
    <div className={`signal-stack ${kind || ''}`}>
      <div className="stack-heading">
        <div>
          <span className="eyebrow">{subtitle}</span>
          <h3>{title}</h3>
        </div>
        <span className="stack-count">4 signals</span>
      </div>
      {order.map((direction) => (
        <SignalPill
          key={direction}
          name={direction}
          actual={signals?.[direction]}
          desired={desired?.[direction]}
        />
      ))}
    </div>
  );
}

function Intersection({ actual, desired, phase, activeDirection }) {
  const actualLights = readSignals(actual);
  const desiredLights = readSignals(desired);
  const directions = [
    { id: 'NORTH', label: 'N', cls: 'north' },
    { id: 'SOUTH', label: 'S', cls: 'south' },
    { id: 'EAST', label: 'E', cls: 'east' },
    { id: 'WEST', label: 'W', cls: 'west' },
  ];

  return (
    <div className="intersection-wrap">
      <div className="intersection-map" aria-label="Intersection signal visualization">
        <div className="road road-horizontal" />
        <div className="road road-vertical" />
        <div className="road-mark mark-h1" />
        <div className="road-mark mark-h2" />
        <div className="road-mark mark-v1" />
        <div className="road-mark mark-v2" />
        <div className="junction-center">
          <span className="center-kicker">ACTIVE PHASE</span>
          <strong>{pretty(phase)}</strong>
          <span>{activeDirection || 'No active direction'}</span>
        </div>
        {directions.map((item) => {
          const value = actualLights[item.id] || 'RED';
          const target = desiredLights[item.id] || 'RED';
          return (
            <div className={`map-signal ${item.cls}`} key={item.id}>
              <span className="map-direction">{item.label}</span>
              <span className={`map-led led-${String(value).toLowerCase()}`} />
              <span className="map-signal-text">{item.id}</span>
              <span className="map-target">→ {target}</span>
            </div>
          );
        })}
        <span className="road-label road-label-n">NORTH</span>
        <span className="road-label road-label-s">SOUTH</span>
        <span className="road-label road-label-e">EAST</span>
        <span className="road-label road-label-w">WEST</span>
      </div>
      <div className="map-legend">
        <span><i className="legend-dot dot-red" /> Actual RED</span>
        <span><i className="legend-dot dot-yellow" /> Actual YELLOW</span>
        <span><i className="legend-dot dot-green" /> Actual GREEN</span>
        <span className="legend-note">Target values are shown beside each signal.</span>
      </div>
    </div>
  );
}

function Badge({ children, tone = 'neutral' }) {
  return <span className={`badge badge-${tone}`}>{children}</span>;
}

function StatCard({ label, value, detail, accent = 'blue' }) {
  return (
    <div className={`stat-card stat-${accent}`}>
      <span className="stat-label">{label}</span>
      <strong>{value}</strong>
      <span className="stat-detail">{detail}</span>
    </div>
  );
}

function SectionTitle({ kicker, title, right }) {
  return (
    <div className="section-title">
      <div>
        {kicker && <span className="eyebrow">{kicker}</span>}
        <h2>{title}</h2>
      </div>
      {right}
    </div>
  );
}

function App() {
  const [junctions, setJunctions] = useState([]);
  const [selectedId, setSelectedId] = useState('');
  const [junction, setJunction] = useState(null);
  const [queues, setQueues] = useState({ NS: [], EW: [], queue_counts: { NS: 0, EW: 0 } });
  const [schedule, setSchedule] = useState(null);
  const [history, setHistory] = useState([]);
  const [historyTotal, setHistoryTotal] = useState(0);
  const [historyType, setHistoryType] = useState('ALL');
  const [historyDirection, setHistoryDirection] = useState('ALL');
  const [historySearch, setHistorySearch] = useState('');
  const [connection, setConnection] = useState('connecting');
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [busy, setBusy] = useState('');
  const [notice, setNotice] = useState(null);
  const [lastUpdated, setLastUpdated] = useState(null);

  const [showCreate, setShowCreate] = useState(false);
  const [newJunctionName, setNewJunctionName] = useState('');

  const [eventType, setEventType] = useState('VEHICLE_ARRIVED');
  const [vehicleId, setVehicleId] = useState('TRUCK-001');
  const [vehicleType, setVehicleType] = useState('TRUCK');
  const [direction, setDirection] = useState('NS');
  const [sequenceNo, setSequenceNo] = useState('1');
  const [autoEmergencyPreempt, setAutoEmergencyPreempt] = useState(true);

  const [manualDirection, setManualDirection] = useState('NS');
  const [controllerCommandId, setControllerCommandId] = useState('');
  const [controllerResult, setControllerResult] = useState('ACK');
  const [ackDelay, setAckDelay] = useState('0');
  const [stressResults, setStressResults] = useState([]);

  const selectedJunction = useMemo(
    () => junctions.find((item) => String(item.id) === String(selectedId)),
    [junctions, selectedId],
  );

  const showNotice = useCallback((type, message) => {
    setNotice({ type, message });
  }, []);

  const refresh = useCallback(async (quiet = false) => {
    if (!quiet) setRefreshing(true);
    try {
      const list = await request('/junctions/');
      setJunctions(Array.isArray(list) ? list : []);
      setConnection('online');

      let activeId = selectedId;
      if (!activeId || !list.some((item) => String(item.id) === String(activeId))) {
        activeId = list.length ? String(list[0].id) : '';
        setSelectedId(activeId);
      }

      if (!activeId) {
        setJunction(null);
        setQueues({ NS: [], EW: [], queue_counts: { NS: 0, EW: 0 } });
        setSchedule(null);
        setHistory([]);
        setHistoryTotal(0);
        setLastUpdated(new Date());
        return;
      }

      const historyQuery = new URLSearchParams({ limit: '100', offset: '0' });
      if (historyType !== 'ALL') historyQuery.set('event_type', historyType);

      const results = await Promise.allSettled([
        request(`/junctions/${activeId}`),
        request(`/telemetry/queues/${activeId}`),
        request(`/junctions/${activeId}/schedule`),
        request(`/junctions/${activeId}/history?${historyQuery.toString()}`),
      ]);

      if (results[0].status === 'fulfilled') setJunction(results[0].value);
      if (results[1].status === 'fulfilled') {
        // The telemetry API wraps vehicle arrays inside `queues` and
        // provides counts separately inside `queue_counts`.
        const queuePayload = results[1].value || {};
        const queueLists = queuePayload.queues || queuePayload;
        setQueues({
          NS: Array.isArray(queueLists.NS) ? queueLists.NS : [],
          EW: Array.isArray(queueLists.EW) ? queueLists.EW : [],
          queue_counts: {
            NS: queuePayload.queue_counts?.NS ?? queueLists.NS?.length ?? 0,
            EW: queuePayload.queue_counts?.EW ?? queueLists.EW?.length ?? 0,
          },
        });
      }
      if (results[2].status === 'fulfilled') setSchedule(results[2].value);
      if (results[3].status === 'fulfilled') {
        setHistory(results[3].value?.history || []);
        setHistoryTotal(results[3].value?.total || 0);
      }

      const failed = results.filter((result) => result.status === 'rejected');
      if (failed.length) {
        showNotice('warning', `Some dashboard data could not refresh: ${failed[0].reason.message}`);
      }
      setLastUpdated(new Date());
    } catch (error) {
      setConnection('offline');
      if (!quiet) showNotice('error', `Backend unavailable: ${error.message}`);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [historyType, selectedId, showNotice]);

  useEffect(() => {
    refresh(false);
    const timer = window.setInterval(() => refresh(true), POLL_INTERVAL);
    return () => window.clearInterval(timer);
  }, [refresh]);

  useEffect(() => {
    if (!notice) return undefined;
    const timer = window.setTimeout(() => setNotice(null), 6500);
    return () => window.clearTimeout(timer);
  }, [notice]);

  const submitCreateJunction = async (event) => {
    event.preventDefault();
    if (!newJunctionName.trim()) return;
    setBusy('create');
    try {
      const result = await request('/junctions/', {
        method: 'POST',
        body: JSON.stringify({ name: newJunctionName.trim() }),
      });
      const created = result?.junction;
      showNotice('success', result?.message || 'Junction created.');
      setNewJunctionName('');
      setShowCreate(false);
      await refresh(true);
      if (created?.id) setSelectedId(String(created.id));
    } catch (error) {
      showNotice('error', error.message);
    } finally {
      setBusy('');
    }
  };

  const submitTelemetry = async (chosenType = eventType, overrides = {}) => {
    if (!selectedId) return;
    const type = overrides.vehicleType || vehicleType;
    const vehicle = overrides.vehicleId || vehicleId.trim();
    const movement = overrides.direction || direction;
    const seq = Number(overrides.sequenceNo ?? sequenceNo);
    if (!vehicle) {
      showNotice('error', 'Enter a vehicle ID first.');
      return null;
    }
    if (!Number.isInteger(seq) || seq < 1) {
      showNotice('error', 'Sequence number must be a positive integer.');
      return null;
    }

    const payload = {
      event_id: `evt-${Date.now()}-${Math.random().toString(16).slice(2, 9)}`,
      junction_id: Number(selectedId),
      vehicle_id: vehicle,
      vehicle_type: type,
      direction: movement,
      event_type: chosenType,
      sequence_no: seq,
      timestamp: new Date().toISOString(),
    };

    const result = await request('/telemetry/events', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    setSequenceNo(String(seq + 1));

    if (chosenType === 'VEHICLE_ARRIVED' && type === 'EMERGENCY' && autoEmergencyPreempt) {
      try {
        const preempt = await request(`/junctions/${selectedId}/commands`, {
          method: 'POST',
          body: JSON.stringify({ command: 'EMERGENCY_PREEMPT' }),
        });
        if (preempt?.command_id) setControllerCommandId(preempt.command_id);
        showNotice('success', 'Emergency arrival recorded and preemption requested.');
      } catch (error) {
        showNotice('warning', `Emergency arrival recorded, but preemption was rejected: ${error.message}`);
      }
    } else {
      showNotice('success', result?.message || 'Telemetry event processed.');
    }

    await refresh(true);
    return result;
  };

  const handleTelemetry = async (chosenType) => {
    setBusy('telemetry');
    try {
      await submitTelemetry(chosenType);
    } catch (error) {
      showNotice('error', error.message);
    } finally {
      setBusy('');
    }
  };

  const sendCommand = async (command, extra = {}) => {
    if (!selectedId) return;
    setBusy(command);
    try {
      const result = await request(`/junctions/${selectedId}/commands`, {
        method: 'POST',
        body: JSON.stringify({ command, ...extra }),
      });
      if (result?.command_id) setControllerCommandId(result.command_id);
      showNotice('success', result?.message || `${pretty(command)} submitted.`);
      await refresh(true);
      return result;
    } catch (error) {
      showNotice('error', error.message);
      return null;
    } finally {
      setBusy('');
    }
  };

  const requestAutomaticTransition = async () => {
    if (!selectedId) return;
    setBusy('automatic');
    try {
      const result = await request(`/junctions/${selectedId}/transition`, { method: 'POST' });
      if (result?.command_id) setControllerCommandId(result.command_id);
      showNotice('success', result?.message || 'Automatic transition requested.');
      await refresh(true);
    } catch (error) {
      showNotice('error', error.message);
    } finally {
      setBusy('');
    }
  };

  const sendControllerResponse = async (event) => {
    event.preventDefault();
    if (!controllerCommandId.trim()) {
      showNotice('error', 'Enter a controller command ID.');
      return;
    }
    setBusy('controller');
    try {
      const result = await request('/controller/ack', {
        method: 'POST',
        body: JSON.stringify({
          command_id: controllerCommandId.trim(),
          result: controllerResult,
          delay_seconds: Number(ackDelay || 0),
        }),
      });
      showNotice('success', result?.message || 'Controller response submitted.');
      await refresh(true);
    } catch (error) {
      showNotice('error', error.message);
    } finally {
      setBusy('');
    }
  };

  const runStressTest = async () => {
    if (!selectedId) return;
    setBusy('stress');
    setStressResults([]);
    const stamp = Date.now();
    const testEvents = [
      { vehicle_id: `STRESS-TRUCK-${stamp}`, vehicle_type: 'TRUCK', direction: 'NS' },
      { vehicle_id: `STRESS-EMERGENCY-${stamp}`, vehicle_type: 'EMERGENCY', direction: 'EW' },
      { vehicle_id: `STRESS-FORKLIFT-${stamp}`, vehicle_type: 'FORKLIFT', direction: 'NS' },
      { vehicle_id: `STRESS-EMPLOYEE-${stamp}`, vehicle_type: 'EMPLOYEE_VEHICLE', direction: 'EW' },
    ];

    const eventCalls = testEvents.map((item) => request('/telemetry/events', {
      method: 'POST',
      body: JSON.stringify({
        event_id: `stress-${stamp}-${item.vehicle_type.toLowerCase()}`,
        junction_id: Number(selectedId),
        vehicle_id: item.vehicle_id,
        vehicle_type: item.vehicle_type,
        direction: item.direction,
        event_type: 'VEHICLE_ARRIVED',
        sequence_no: 1,
        timestamp: new Date().toISOString(),
      }),
    }).then((data) => ({ label: `${item.vehicle_type} arrival`, ok: true, message: data?.status || 'Accepted' })));

    const manualCall = request(`/junctions/${selectedId}/commands`, {
      method: 'POST',
      body: JSON.stringify({ command: 'MANUAL_GREEN_REQUEST', direction: manualDirection }),
    }).then((data) => {
      if (data?.command_id) setControllerCommandId(data.command_id);
      return { label: 'Manual override request', ok: true, message: data?.message || 'Accepted' };
    });

    const outcomes = await Promise.allSettled([...eventCalls, manualCall]);
    const results = outcomes.map((outcome, index) => {
      if (outcome.status === 'fulfilled') return outcome.value;
      return {
        label: index < 4 ? `${testEvents[index].vehicle_type} arrival` : 'Manual override request',
        ok: false,
        message: outcome.reason?.message || 'Request rejected',
      };
    });
    setStressResults(results);

    const emergencyAccepted = results[1]?.ok;
    if (emergencyAccepted) {
      try {
        const preempt = await request(`/junctions/${selectedId}/commands`, {
          method: 'POST',
          body: JSON.stringify({ command: 'EMERGENCY_PREEMPT' }),
        });
        if (preempt?.command_id) setControllerCommandId(preempt.command_id);
        setStressResults((current) => [...current, {
          label: 'Emergency preemption',
          ok: true,
          message: preempt?.message || 'Preemption requested',
        }]);
      } catch (error) {
        setStressResults((current) => [...current, {
          label: 'Emergency preemption',
          ok: false,
          message: error.message,
        }]);
      }
    }

    showNotice('info', 'Concurrent stress test finished. Review accepted and rejected requests below.');
    await refresh(true);
    setBusy('');
  };

  const actual = readSignals(junction?.state?.actual_signals);
  const desired = readSignals(junction?.state?.desired_signals);
  const mode = junction?.mode || selectedJunction?.mode || 'UNKNOWN';
  const controllerStatus = junction?.controller_status || selectedJunction?.controller_status || 'UNKNOWN';
  const queueCountNS = queues?.queue_counts?.NS ?? queues?.NS?.length ?? 0;
  const queueCountEW = queues?.queue_counts?.EW ?? queues?.EW?.length ?? 0;
  const totalQueued = queueCountNS + queueCountEW;
  const phase = junction?.state?.phase || 'NO STATE';
  const activeDirection = junction?.state?.active_direction || 'NONE';
  const hasEmergencyVehicle = [...(queues.NS || []), ...(queues.EW || [])]
    .some((vehicle) => vehicle.vehicle_type === 'EMERGENCY');
  const manualRequestDisabled = Boolean(busy) || !selectedId || mode === 'DEGRADED' || mode === 'EMERGENCY';
  const automaticRequestDisabled = Boolean(busy) || !selectedId || mode !== 'AUTOMATIC';
  const emergencyRequestDisabled = Boolean(busy) || !selectedId || mode === 'DEGRADED' || !hasEmergencyVehicle;
  const returnAutomaticDisabled = Boolean(busy) || !selectedId || mode === 'AUTOMATIC' || mode === 'DEGRADED' || (mode === 'EMERGENCY' && hasEmergencyVehicle);

  const visibleHistory = useMemo(() => {
    const search = historySearch.trim().toLowerCase();
    return history.filter((record) => {
      const text = `${record.event_type || ''} ${record.description || ''}`.toLowerCase();
      if (historyDirection !== 'ALL' && !text.includes(historyDirection.toLowerCase())) return false;
      if (search && !text.includes(search)) return false;
      return true;
    });
  }, [history, historyDirection, historySearch]);

  const modeTone = mode === 'AUTOMATIC' ? 'green' : mode === 'EMERGENCY' ? 'red' : mode === 'DEGRADED' ? 'red' : mode === 'MANUAL' ? 'amber' : 'neutral';
  const controllerTone = controllerStatus === 'ONLINE' ? 'green' : controllerStatus === 'OFFLINE' || controllerStatus === 'ERROR' ? 'red' : 'neutral';

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand-lockup">
          <div className="brand-mark"><span /><span /><span /><span /></div>
          <div>
            <div className="brand-name">FLOOR<span>/</span>CTRL</div>
            <div className="brand-sub">FACTORY INTERLOCK</div>
          </div>
        </div>

        <div className="plant-selector">
          <span className="eyebrow">FACILITY</span>
          <strong>Plant Operations</strong>
          <span className="plant-dot"><i /> System console</span>
        </div>

        <nav className="side-nav">
          <a className="nav-link active" href="#overview"><span className="nav-icon">◫</span> Overview</a>
          <a className="nav-link" href="#operator"><span className="nav-icon">⌘</span> Operator controls</a>
          <a className="nav-link" href="#history"><span className="nav-icon">≡</span> Event history</a>
        </nav>

        <div className="sidebar-bottom">
          <div className="connection-card">
            <span className="eyebrow">API CONNECTION</span>
            <div className="connection-state">
              <i className={`connection-dot ${connection}`} />
              <strong>{connection === 'online' ? 'Backend connected' : connection === 'offline' ? 'Backend unavailable' : 'Connecting…'}</strong>
            </div>
            <span className="connection-url">127.0.0.1:8000</span>
          </div>
          <div className="sidebar-foot">OPERATOR CONSOLE <span>V1.0</span></div>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div className="breadcrumb">OPERATIONS <span>/</span> INTERLOCK MONITOR</div>
          <div className="topbar-right">
            <span className={`live-indicator ${connection}`}><i /> {connection === 'online' ? 'LIVE DATA' : 'NOT CONNECTED'}</span>
            <span className="poll-label">Refresh · 2.5s</span>
          </div>
        </header>

        <div className="page-wrap">
          {notice && (
            <div className={`notice notice-${notice.type}`} role="status">
              <span className="notice-symbol">{notice.type === 'success' ? '✓' : notice.type === 'error' ? '!' : 'i'}</span>
              <span>{notice.message}</span>
              <button className="notice-close" onClick={() => setNotice(null)} aria-label="Dismiss notification">×</button>
            </div>
          )}

          <section className="page-heading" id="overview">
            <div>
              <span className="eyebrow">FACTORY LOGISTICS · BAY INTERLOCK</span>
              <h1>Traffic control <span>center</span></h1>
              <p>Monitor junction conditions, coordinate vehicle movement, and manage controller responses.</p>
            </div>
            <div className="heading-actions">
              <label className="junction-picker">
                <span>ACTIVE JUNCTION</span>
                <select value={selectedId} onChange={(event) => setSelectedId(event.target.value)} disabled={!junctions.length}>
                  {junctions.length === 0 && <option value="">No junctions found</option>}
                  {junctions.map((item) => (
                    <option value={String(item.id)} key={item.id}>{item.name} · #{item.id}</option>
                  ))}
                </select>
              </label>
              <button className="button button-secondary" onClick={() => refresh(false)} disabled={refreshing}>
                <span className={refreshing ? 'spin' : ''}>↻</span> Refresh
              </button>
              <button className="button button-primary" onClick={() => setShowCreate(true)}>＋ New junction</button>
            </div>
          </section>

          {showCreate && (
            <form className="create-panel" onSubmit={submitCreateJunction}>
              <div>
                <span className="eyebrow">JUNCTION MANAGEMENT</span>
                <h3>Create a junction</h3>
              </div>
              <input value={newJunctionName} onChange={(event) => setNewJunctionName(event.target.value)} placeholder="e.g. Junction B" minLength={2} maxLength={50} required />
              <button className="button button-primary" disabled={busy === 'create'}>{busy === 'create' ? 'Creating…' : 'Create junction'}</button>
              <button className="button button-ghost" type="button" onClick={() => setShowCreate(false)}>Cancel</button>
            </form>
          )}

          {!selectedId && !loading ? (
            <div className="empty-state">
              <div className="empty-icon">＋</div>
              <h2>No junctions configured</h2>
              <p>Create a junction to begin monitoring factory traffic.</p>
              <button className="button button-primary" onClick={() => setShowCreate(true)}>Create first junction</button>
            </div>
          ) : (
            <>
              <section className="status-strip">
                <div className="status-strip-title">
                  <span className="eyebrow">CURRENT OPERATING STATUS</span>
                  <div className="status-name">{junction?.name || selectedJunction?.name || 'Loading junction…'}</div>
                </div>
                <div className="status-items">
                  <div className="status-item"><span>MODE</span><Badge tone={modeTone}>{pretty(mode)}</Badge></div>
                  <div className="status-item"><span>CONTROLLER</span><Badge tone={controllerTone}>{pretty(controllerStatus)}</Badge></div>
                  <div className="status-item"><span>PHASE</span><Badge tone={phase === 'DEGRADED' ? 'red' : 'blue'}>{pretty(phase)}</Badge></div>
                  <div className="status-item"><span>UPDATED</span><b>{lastUpdated ? lastUpdated.toLocaleTimeString() : '—'}</b></div>
                </div>
              </section>

              <section className="stats-grid">
                <StatCard label="NS QUEUE" value={loading ? '—' : queueCountNS} detail="North ↕ South movement" accent="blue" />
                <StatCard label="EW QUEUE" value={loading ? '—' : queueCountEW} detail="East ↔ West movement" accent="teal" />
                <StatCard label="TOTAL VEHICLES" value={loading ? '—' : totalQueued} detail="Currently waiting" accent="amber" />
                <StatCard label="PRIORITY DIRECTION" value={schedule?.selected_direction || '—'} detail={schedule ? `Score · NS ${schedule.scores?.NS ?? 0} / EW ${schedule.scores?.EW ?? 0}` : 'Awaiting schedule data'} accent="violet" />
              </section>

              <div className="dashboard-grid">
                <section className="panel intersection-panel">
                  <SectionTitle kicker="LIVE INTERSECTION" title="Signal overview" right={<Badge tone="blue">Auto refresh</Badge>} />
                  {junction?.state ? (
                    <Intersection
                      actual={actual}
                      desired={desired}
                      phase={phase}
                      activeDirection={activeDirection}
                    />
                  ) : (
                    <div className="inline-empty">Signal state has not been initialized for this junction.</div>
                  )}
                  <div className="signal-comparison">
                    <SignalStack title="Actual state" subtitle="CONTROLLER CONFIRMED" signals={actual} desired={desired} kind="actual-stack" />
                    <SignalStack title="Desired state" subtitle="REQUESTED CONFIGURATION" signals={desired} desired={actual} kind="desired-stack" />
                  </div>
                </section>

                <section className="panel queue-panel">
                  <SectionTitle kicker="VEHICLE TELEMETRY" title="Waiting queues" right={<span className="tiny-muted">{totalQueued} total</span>} />
                  <div className="queue-direction">
                    <div className="queue-head"><div><span className="direction-chip ns-chip">NS</span><b>North ↕ South</b></div><strong>{queueCountNS}</strong></div>
                    {queues.NS?.length ? queues.NS.map((vehicle) => (
                      <div className="vehicle-row" key={`${vehicle.vehicle_id}-${vehicle.arrived_at}`}>
                        <div className="vehicle-glyph">▰</div>
                        <div className="vehicle-info"><b>{vehicle.vehicle_id}</b><span>{pretty(vehicle.vehicle_type)} · {formatTime(vehicle.arrived_at)}</span></div>
                        {vehicle.vehicle_type === 'EMERGENCY' && <Badge tone="red">Priority</Badge>}
                      </div>
                    )) : <div className="queue-empty">No vehicles waiting in NS.</div>}
                  </div>
                  <div className="queue-direction">
                    <div className="queue-head"><div><span className="direction-chip ew-chip">EW</span><b>East ↔ West</b></div><strong>{queueCountEW}</strong></div>
                    {queues.EW?.length ? queues.EW.map((vehicle) => (
                      <div className="vehicle-row" key={`${vehicle.vehicle_id}-${vehicle.arrived_at}`}>
                        <div className="vehicle-glyph">▰</div>
                        <div className="vehicle-info"><b>{vehicle.vehicle_id}</b><span>{pretty(vehicle.vehicle_type)} · {formatTime(vehicle.arrived_at)}</span></div>
                        {vehicle.vehicle_type === 'EMERGENCY' && <Badge tone="red">Priority</Badge>}
                      </div>
                    )) : <div className="queue-empty">No vehicles waiting in EW.</div>}
                  </div>
                  <div className="schedule-box">
                    <div><span className="eyebrow">SCHEDULER FORMULA</span><strong>3Q + 5P + 0.1W + 2S</strong></div>
                    <span className="schedule-pick">{schedule?.selected_direction ? `${schedule.selected_direction} selected` : 'No movement selected'}</span>
                  </div>
                </section>
              </div>

              <section className="panel operator-panel" id="operator">
                <SectionTitle kicker="OPERATOR WORKSTATION" title="Control & simulation" right={<Badge tone="amber">Operator actions</Badge>} />
                <div className="controls-grid">
                  <div className="control-card">
                    <div className="control-card-heading"><span className="control-icon icon-cyan">⇄</span><div><h3>Vehicle telemetry</h3><p>Submit arrival or clearance events.</p></div></div>
                    <div className="form-grid">
                      <label className="field"><span>EVENT</span><select value={eventType} onChange={(event) => setEventType(event.target.value)}>{EVENT_TYPES.map((item) => <option key={item} value={item}>{pretty(item)}</option>)}</select></label>
                      <label className="field"><span>VEHICLE TYPE</span><select value={vehicleType} onChange={(event) => setVehicleType(event.target.value)}>{VEHICLE_TYPES.map((item) => <option key={item} value={item}>{pretty(item)}</option>)}</select></label>
                      <label className="field"><span>VEHICLE ID</span><input value={vehicleId} onChange={(event) => setVehicleId(event.target.value)} placeholder="e.g. TRUCK-021" /></label>
                      <label className="field"><span>DIRECTION</span><select value={direction} onChange={(event) => setDirection(event.target.value)}><option value="NS">NS · North / South</option><option value="EW">EW · East / West</option></select></label>
                      <label className="field"><span>SEQUENCE NO.</span><input type="number" min="1" step="1" value={sequenceNo} onChange={(event) => setSequenceNo(event.target.value)} /></label>
                    </div>
                    {vehicleType === 'EMERGENCY' && eventType === 'VEHICLE_ARRIVED' && (
                      <label className="check-line"><input type="checkbox" checked={autoEmergencyPreempt} onChange={(event) => setAutoEmergencyPreempt(event.target.checked)} /> Request emergency preemption after arrival</label>
                    )}
                    <div className="button-row">
                      <button className="button button-primary" disabled={busy === 'telemetry' || !selectedId} onClick={() => handleTelemetry('VEHICLE_ARRIVED')}>＋ Record arrival</button>
                      <button className="button button-secondary" disabled={busy === 'telemetry' || !selectedId} onClick={() => handleTelemetry('VEHICLE_CLEARED')}>✓ Record clearance</button>
                    </div>
                    <p className="field-hint">Use a new event ID automatically generated by the console. For a vehicle already known to the API, enter its next valid sequence number.</p>
                  </div>

                  <div className="control-card">
                    <div className="control-card-heading"><span className="control-icon icon-amber">⌘</span><div><h3>Operator commands</h3><p>Change operating mode through intent commands.</p></div></div>
                    <label className="field"><span>MANUAL GREEN DIRECTION</span><select value={manualDirection} onChange={(event) => setManualDirection(event.target.value)}><option value="NS">NS · North / South</option><option value="EW">EW · East / West</option></select></label>
                    <div className="button-stack">
                      <button className="button button-secondary full-button" disabled={manualRequestDisabled} onClick={() => sendCommand('MANUAL_GREEN_REQUEST', { direction: manualDirection })}>Request manual green · {manualDirection}</button>
                      <button className="button button-secondary full-button" disabled={automaticRequestDisabled} onClick={() => requestAutomaticTransition()}>Request automatic schedule</button>
                      <button className="button button-danger full-button" disabled={emergencyRequestDisabled} onClick={() => sendCommand('EMERGENCY_PREEMPT')}>Emergency preemption</button>
                      <button className="button button-ghost full-button" disabled={returnAutomaticDisabled} onClick={() => sendCommand('RETURN_TO_AUTOMATIC')}>Return to automatic mode</button>
                    </div>
                    <p className="field-hint">Commands are submitted as intents. The console never writes signal colors directly.</p>
                    {!hasEmergencyVehicle && <p className="field-hint">Emergency preemption becomes available when an EMERGENCY vehicle is present in a queue.</p>}
                    {mode === 'DEGRADED' && <p className="field-hint">Operator commands are disabled while the junction is DEGRADED.</p>}
                    {mode !== 'AUTOMATIC' && mode !== 'DEGRADED' && <p className="field-hint">Automatic scheduling is available only in AUTOMATIC mode.</p>}
                  </div>

                  <div className="control-card controller-card">
                    <div className="control-card-heading"><span className="control-icon icon-violet">⌁</span><div><h3>Controller adapter</h3><p>Simulate controller response and communication delay.</p></div></div>
                    <form onSubmit={sendControllerResponse}>
                      <label className="field"><span>COMMAND ID</span><input value={controllerCommandId} onChange={(event) => setControllerCommandId(event.target.value)} placeholder="Paste pending command ID" /></label>
                      <div className="form-grid two-col">
                        <label className="field"><span>RESPONSE</span><select value={controllerResult} onChange={(event) => setControllerResult(event.target.value)}><option value="ACK">ACK · Executed</option><option value="NACK">NACK · Rejected</option><option value="OFFLINE">OFFLINE · Unavailable</option></select></label>
                        <label className="field"><span>DELAY (SECONDS)</span><input type="number" min="0" max="120" step="0.5" value={ackDelay} onChange={(event) => setAckDelay(event.target.value)} /></label>
                      </div>
                      <button className="button button-primary full-button" disabled={busy === 'controller' || !controllerCommandId.trim()}>{busy === 'controller' ? 'Sending response…' : 'Send controller response'}</button>
                    </form>
                    <p className="field-hint">The backend does not currently expose a pending-command list. Use the command ID returned by a transition request or paste the ID from the API response.</p>
                  </div>
                </div>
                <div className="stress-banner">
                  <div><span className="eyebrow">RACE-CONDITION DEMONSTRATION</span><h3>Concurrent stress test</h3><p>Fire four vehicle arrivals and one manual command in rapid succession, then request emergency preemption if the emergency arrival was accepted.</p></div>
                  <button className="button button-stress" disabled={busy === 'stress' || !selectedId} onClick={runStressTest}>{busy === 'stress' ? <><span className="spin">↻</span> Running test…</> : '▶ Run concurrent test'}</button>
                </div>
                {stressResults.length > 0 && (
                  <div className="stress-results">
                    <div className="stress-results-heading"><b>Stress test results</b><span>{stressResults.filter((item) => item.ok).length} accepted · {stressResults.filter((item) => !item.ok).length} rejected</span></div>
                    {stressResults.map((item, index) => (
                      <div className="stress-result-row" key={`${item.label}-${index}`}>
                        <span className={item.ok ? 'result-ok' : 'result-fail'}>{item.ok ? '✓' : '×'}</span>
                        <b>{item.label}</b><span>{item.message}</span>
                      </div>
                    ))}
                  </div>
                )}
              </section>

              <section className="panel history-panel" id="history">
                <SectionTitle kicker="IMMUTABLE AUDIT TRAIL" title="Event history" right={<span className="tiny-muted">{historyTotal} records on server</span>} />
                <div className="history-filters">
                  <label className="field"><span>EVENT TYPE</span><select value={historyType} onChange={(event) => setHistoryType(event.target.value)}>{HISTORY_TYPES.map((item) => <option key={item} value={item}>{item === 'ALL' ? 'All event types' : pretty(item)}</option>)}</select></label>
                  <label className="field"><span>DIRECTION</span><select value={historyDirection} onChange={(event) => setHistoryDirection(event.target.value)}><option value="ALL">All directions</option><option value="NS">NS</option><option value="EW">EW</option></select></label>
                  <label className="field search-field"><span>SEARCH DESCRIPTION</span><input value={historySearch} onChange={(event) => setHistorySearch(event.target.value)} placeholder="Search vehicle, command, or event…" /></label>
                  <button className="button button-secondary" onClick={() => refresh(false)} disabled={refreshing}>↻ Reload</button>
                </div>
                <div className="table-wrap">
                  <table>
                    <thead><tr><th>EVENT</th><th>DESCRIPTION</th><th>RECORDED AT</th><th>RECORD ID</th></tr></thead>
                    <tbody>
                      {visibleHistory.length ? visibleHistory.map((record) => (
                        <tr key={record.id}>
                          <td><Badge tone={record.event_type === 'EMERGENCY_PREEMPT' ? 'red' : record.event_type === 'MANUAL_GREEN_REQUEST' ? 'amber' : 'neutral'}>{pretty(record.event_type)}</Badge></td>
                          <td className="history-description">{record.description || '—'}</td>
                          <td className="table-time">{formatTime(record.created_at)}</td>
                          <td className="record-id">#{record.id}</td>
                        </tr>
                      )) : <tr><td colSpan="4" className="table-empty">No audit records match the current filters.</td></tr>}
                    </tbody>
                  </table>
                </div>
                <div className="history-foot"><span>Showing {visibleHistory.length} of {historyTotal} matching server records</span><span>Auto-refreshes every 2.5 seconds</span></div>
              </section>
            </>
          )}

          <footer className="page-footer"><span>FACTORY FLOOR TRAFFIC & BAY INTERLOCK SYSTEM</span><span>Operator console · React + Vite</span></footer>
        </div>
      </main>
    </div>
  );
}

export default App;
