import { Landmark } from 'lucide-react'
import { Link } from 'react-router-dom'

type BrandProps = {
  className?: string
}

export default function Brand({ className = '' }: BrandProps) {
  return (
    <Link aria-label="FormAI home" className={`brand ${className}`} to="/">
      <span aria-hidden="true" className="brand__mark">
        <Landmark size={22} strokeWidth={2} />
      </span>
      <span className="brand__text">
        <span className="brand__name">FormAI</span>
        <span className="brand__tagline">Your voice is your form.</span>
      </span>
    </Link>
  )
}
