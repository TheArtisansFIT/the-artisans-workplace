import { useMemo } from 'react'
import { buildRealQr } from '../../utils/qr.js'

export default function QrPlaceholder({ value = 'SplitNest', label = 'QR code' }) {
  const { size, cells } = useMemo(() => buildRealQr(value), [value])

  return (
    <div className="qr-frame">
      <div
        className="qr-grid"
        role="img"
        aria-label={`${label} for ${value}`}
        style={{ gridTemplateColumns: `repeat(${size}, 1fr)` }}
      >
        {cells.map((dark, index) => (
          <span key={index} className={dark ? 'is-dark' : ''} />
        ))}
      </div>
    </div>
  )
}
