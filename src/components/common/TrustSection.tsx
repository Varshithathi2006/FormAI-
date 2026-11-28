import { HandHeart, MessageCircleMore, ShieldCheck } from 'lucide-react'

const trustPoints = [
  {
    title: 'You speak naturally',
    description: 'No special words or form-filling experience needed.',
    Icon: MessageCircleMore,
  },
  {
    title: 'You review before creating your draft',
    description: 'Your details are meant to be checked and corrected by you.',
    Icon: ShieldCheck,
  },
  {
    title: 'Human assistance is always available',
    description: 'You can ask a person for help whenever you need it.',
    Icon: HandHeart,
  },
]

export default function TrustSection() {
  return (
    <section aria-labelledby="trust-title" className="trust-section">
      <div className="trust-section__heading">
        <p className="eyebrow">Built around you</p>
        <h2 id="trust-title">You stay in control.</h2>
      </div>
      <ul className="trust-list">
        {trustPoints.map(({ title, description, Icon }) => (
          <li className="trust-point" key={title}>
            <span aria-hidden="true" className="trust-point__icon">
              <Icon size={21} strokeWidth={1.8} />
            </span>
            <div>
              <h3>{title}</h3>
              <p>{description}</p>
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}
