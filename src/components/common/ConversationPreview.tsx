import {
  ArrowDown,
  ArrowRight,
  AudioLines,
  Check,
  Circle,
  FileText,
  Sparkles,
} from 'lucide-react'
import type { CSSProperties } from 'react'

const extractedDetails = [
  { label: 'Full name', value: 'Lakshmi' },
  { label: 'Occupation', value: 'Farmer' },
  { label: 'Location', value: 'Coimbatore' },
  { label: 'Account type', value: 'Savings' },
]

export default function ConversationPreview() {
  return (
    <div
      aria-label="Example showing natural conversation, AI understanding, and a structured application"
      className="conversation-preview"
    >
      <div className="conversation-preview__topline">
        <span className="conversation-preview__status">
          <span aria-hidden="true" />
          A FormAI concept
        </span>
        <span className="conversation-preview__sample">Sample conversation</span>
      </div>

      <div className="conversation-flow" aria-hidden="true">
        <span className="conversation-flow__step is-complete">
          <AudioLines size={16} />
          Conversation
        </span>
        <span className="conversation-flow__line" />
        <span className="conversation-flow__step is-current">
          <Sparkles size={16} />
          Understanding
        </span>
        <span className="conversation-flow__line" />
        <span className="conversation-flow__step">
          <FileText size={16} />
          Application
        </span>
      </div>

      <div className="conversation-message">
        <div className="conversation-message__avatar" aria-hidden="true">
          L
        </div>
        <div className="conversation-message__body">
          <p className="conversation-message__speaker">Customer</p>
          <blockquote>
            “My name is Lakshmi. I am a farmer. I live near Coimbatore and want
            to open a savings account.”
          </blockquote>
        </div>
        <span aria-hidden="true" className="conversation-message__sound">
          <AudioLines size={19} />
        </span>
      </div>

      <div className="preview-connector" aria-hidden="true">
        <span />
        <ArrowDown size={16} />
      </div>

      <section
        aria-label="Example structured application details"
        className="extraction-card"
      >
        <div className="extraction-card__header">
          <div className="extraction-card__icon" aria-hidden="true">
            <Sparkles size={18} />
          </div>
          <div>
            <h2>Application details</h2>
            <p>Example of what FormAI could understand</p>
          </div>
          <span className="extraction-card__badge">EXAMPLE</span>
        </div>
        <ul className="extraction-list">
          {extractedDetails.map((detail, index) => (
            <li
              className="extraction-list__item"
              key={detail.label}
              style={{ '--reveal-order': index } as CSSProperties}
            >
              <span aria-hidden="true" className="extraction-list__check">
                <Check size={14} strokeWidth={2.8} />
              </span>
              <span className="extraction-list__label">{detail.label}</span>
              <span className="extraction-list__value">{detail.value}</span>
            </li>
          ))}
          <li
            className="extraction-list__item extraction-list__item--missing"
            style={{ '--reveal-order': extractedDetails.length } as CSSProperties}
          >
            <span aria-hidden="true" className="extraction-list__check">
              <Circle size={14} />
            </span>
            <span className="extraction-list__label">Mobile number</span>
            <span className="extraction-list__value">Not provided</span>
          </li>
        </ul>
      </section>

      <div className="preview-result" aria-hidden="true">
        <span className="preview-result__rule" />
        <span>Natural conversation, organized for review</span>
        <ArrowRight size={16} />
      </div>
    </div>
  )
}
