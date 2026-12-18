import { useState, type FormEvent } from "react"
import { createRoot } from "react-dom/client"
import "./style.css"

type Report = {
  model_version: string; rows: Record<string, number>
  models: Record<string, Record<string, number>>
  feature_drift_psi: Record<string, number>
  pipeline_events_per_second: number
}
type Alert = {
  event_id: string; timestamp: string; source_ip: string; user_id: string
  anomaly_score: number; suspicious_probability: number; models: string[]
}
type Relationship = { source_ip: string; users: string[]; devices: string[]; failures: number }
type Page = { total: number; items: Alert[] }
const size = 25
const metrics = [
  ["precision", "Precision"], ["recall", "Recall"], ["f1", "F1"],
  ["pr_auc_average_precision", "Average precision"], ["false_positive_rate", "False-positive rate"],
]

async function get<T>(path: string, token: string): Promise<T> {
  const response = await fetch(path, { headers: { Authorization: "Bearer " + token } })
  if (!response.ok) throw new Error(path.split("?")[0] + " returned HTTP " + response.status)
  return response.json() as Promise<T>
}

function App() {
  const [token, setToken] = useState("")
  const [report, setReport] = useState<Report>()
  const [alerts, setAlerts] = useState<Page>()
  const [relationships, setRelationships] = useState<Relationship[]>([])
  const [graphError, setGraphError] = useState("")
  const [error, setError] = useState("")
  const [loading, setLoading] = useState(false)
  const [offset, setOffset] = useState(0)

  const getAlerts = (start: number) => get<Page>("/v1/alerts?limit=" + size + "&offset=" + start, token)

  async function refresh(event: FormEvent) {
    event.preventDefault()
    setLoading(true)
    setError("")
    setGraphError("")
    setReport(undefined)
    setAlerts(undefined)
    setRelationships([])
    try {
      const [nextReport, nextAlerts] = await Promise.all([get<Report>("/v1/report", token), getAlerts(0)])
      setReport(nextReport)
      setAlerts(nextAlerts)
      setOffset(0)
      try {
        const graph = await get<{ items: Relationship[] }>("/v1/relationships", token)
        setRelationships(graph.items)
      } catch (err) {
        setGraphError(String(err))
      }
    } catch (err) {
      setError(String(err))
    } finally {
      setLoading(false)
    }
  }

  async function move(next: number) {
    setLoading(true)
    setError("")
    try {
      setAlerts(await getAlerts(next))
      setOffset(next)
    } catch (err) {
      setError(String(err))
    } finally {
      setLoading(false)
    }
  }

  return <main>
    <header><div><h1>Sentinel</h1><p>Security analytics for synthetic authentication and network logs</p></div>
      <form onSubmit={refresh}><label htmlFor="token">API token</label>
        <div><input id="token" type="password" value={token} onChange={event => setToken(event.target.value)} required />
          <button disabled={loading}>{loading ? "Loading…" : "Load report"}</button></div></form>
    </header>
    {error && <p role="alert">{error}</p>}
    {report && <>
      <section className="summary"><div>Model version<strong>{report.model_version}</strong></div>
        <div>Holdout events<strong>{report.rows.test}</strong></div>
        <div>Flagged events<strong>{alerts?.total ?? 0}</strong></div>
        <div>Batch throughput<strong>{report.pipeline_events_per_second.toFixed(1)} events/s</strong></div></section>
      <section><h2>Model performance</h2><div className="table"><table><thead><tr>
        <th>Model</th>{metrics.map(([key, label]) => <th key={key}>{label}</th>)}
      </tr></thead><tbody>{Object.entries(report.models).map(([name, scores]) => <tr key={name}>
        <th>{name === "xgboost" ? "XGBoost" : "Isolation Forest"}</th>
        {metrics.map(([key]) => <td key={key}>{(scores[key] * 100).toFixed(1)}%</td>)}
      </tr>)}</tbody></table></div>
      <h3>Feature drift <small>Population Stability Index</small></h3>
      <dl>{Object.entries(report.feature_drift_psi).map(([name, value]) =>
        <div key={name}><dt>{name}</dt><dd>{value.toFixed(3)}</dd></div>)}</dl></section>
      <section><h2>Suspicious events</h2>{!alerts?.items.length ? <p>No holdout alerts.</p> :
        <div className="table"><table><thead><tr><th>Time (UTC)</th><th>Event</th><th>User</th><th>Source IP</th><th>Anomaly score</th><th>XGBoost score</th><th>Flagged by</th></tr></thead>
          <tbody>{alerts.items.map(alert => <tr key={alert.event_id}><td>{alert.timestamp}</td><td>{alert.event_id}</td>
            <td>{alert.user_id}</td><td>{alert.source_ip}</td><td>{alert.anomaly_score.toFixed(3)}</td>
            <td>{alert.suspicious_probability.toFixed(3)}</td><td>{alert.models.join(", ")}</td></tr>)}</tbody>
        </table></div>}
        {alerts && alerts.total > size && <nav aria-label="Alert pages">
          <button disabled={loading || offset === 0} onClick={() => void move(offset - size)}>Previous</button>
          <span>{offset + 1}–{Math.min(offset + size, alerts.total)} of {alerts.total}</span>
          <button disabled={loading || offset + size >= alerts.total} onClick={() => void move(offset + size)}>Next</button>
        </nav>}</section>
      <section><h2>Network relationships</h2><p>Source IPs with failed logins for at least three distinct users.</p>
        {graphError ? <p role="status">{graphError}</p> : relationships.length === 0 ? <p>No matching relationships.</p> :
          <div className="table"><table><thead><tr><th>Source IP</th><th>Failures</th><th>Users</th><th>Devices</th></tr></thead>
            <tbody>{relationships.map(row => <tr key={row.source_ip}><td>{row.source_ip}</td><td>{row.failures}</td>
              <td>{row.users.join(", ")}</td><td>{row.devices.join(", ")}</td></tr>)}</tbody></table></div>}</section>
    </>}
  </main>
}

createRoot(document.getElementById("root")!).render(<App />)

