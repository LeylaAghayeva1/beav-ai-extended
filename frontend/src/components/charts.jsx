export function BarList({ items, empty = 'No data yet.' }) {
  if (!items?.length) return <p className="muted small">{empty}</p>
  const max = Math.max(...items.map((i) => i.count), 1)
  return (
    <div className="bars">
      {items.map((i) => (
        <div className="bar-row" key={i.label} title={`${i.label}: ${i.count}`}>
          <span className="lab">{i.label}</span>
          <div className="bar-track"><div className="bar-fill" style={{ width: `${(i.count / max) * 100}%` }} /></div>
          <span className="val">{i.count}</span>
        </div>
      ))}
    </div>
  )
}

export function Columns({ points, label = 'applications' }) {
  const max = Math.max(...points.map((p) => p.count), 1)
  const fmt = (d) => new Date(d + 'T00:00:00').toLocaleDateString(undefined, { day: 'numeric', month: 'short' })
  return (
    <div>
      <div className="cols" role="img" aria-label={`Daily ${label}, last ${points.length} days`}>
        {points.map((p) => (
          <div className="col" key={p.date}>
            <i style={{ height: `${(p.count / max) * 100}%` }} />
            <span className="tip">{fmt(p.date)}: {p.count} {label}</span>
          </div>
        ))}
      </div>
      <div className="cols-axis"><span>{fmt(points[0].date)}</span><span>max {max}</span><span>{fmt(points.at(-1).date)}</span></div>
    </div>
  )
}
