import { useEffect, useState } from 'react'

/** Headshot or logo with initials fallback when the file is missing. */
export default function Pic({ src, name, className = '', size }: { src: string | null; name: string; className?: string; size?: number }) {
  const [bad, setBad] = useState(false)
  useEffect(() => setBad(false), [src])
  const style = size ? { width: size, height: size } : undefined
  if (!src || bad) {
    const ini = name.split(/\s+/).map(w => w[0]).join('').slice(0, 2)
    return <span className={`pic fallback ${className}`} style={style} aria-hidden="true">{ini}</span>
  }
  return <img className={`pic ${className}`} style={style} src={src} alt="" loading="lazy" onError={() => setBad(true)} />
}
