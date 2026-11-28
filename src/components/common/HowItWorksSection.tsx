import { CheckCircle2, MessageCircle, Sparkles } from 'lucide-react'

const steps = [
  {
    number: '01',
    title: 'Speak naturally',
    description: 'Tell us what you need in your own words.',
    Icon: MessageCircle,
  },
  {
    number: '02',
    title: 'AI understands',
    description: 'FormAI understands your response and fills multiple fields.',
    Icon: Sparkles,
  },
  {
    number: '03',
    title: 'Review and complete',
    description: 'Review, correct, and approve your application draft.',
    Icon: CheckCircle2,
  },
]

export default function HowItWorksSection() {
  return (
    <section
      aria-labelledby="how-it-works-title"
      className="how-it-works"
      id="how-it-works"
      tabIndex={-1}
    >
      <div className="section-heading">
        <p className="eyebrow">Everyday access for all</p>
        <h2 id="how-it-works-title">A simpler way to get started.</h2>
        <p>
          A conversation can be easier than a form. Here is how FormAI is
          designed to help.
        </p>
      </div>
      <ol className="steps-list">
        {steps.map(({ number, title, description, Icon }) => (
          <li className="step-item" key={number}>
            <span className="step-item__number">{number}</span>
            <span className="step-item__icon" aria-hidden="true">
              <Icon size={24} strokeWidth={1.8} />
            </span>
            <h3>{title}</h3>
            <p>{description}</p>
          </li>
        ))}
      </ol>
    </section>
  )
}
