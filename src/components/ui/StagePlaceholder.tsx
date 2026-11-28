type StagePlaceholderProps = {
  eyebrow: string
  title: string
  description: string
  note: string
}

export default function StagePlaceholder({
  eyebrow,
  title,
  description,
  note,
}: StagePlaceholderProps) {
  return (
    <section aria-labelledby="page-title" className="stage-page">
      <p className="eyebrow">{eyebrow}</p>
      <h1 id="page-title">{title}</h1>
      <p className="stage-page__description">{description}</p>
      <div className="notice-card">
        <span aria-hidden="true" className="notice-card__indicator" />
        <div>
          <h2>This screen is a placeholder</h2>
          <p>{note}</p>
        </div>
      </div>
    </section>
  )
}
