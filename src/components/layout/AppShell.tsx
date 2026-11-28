import { Link, Outlet, useLocation } from 'react-router-dom'
import { applicationStages } from '../../constants/applicationStages'
import Brand from '../common/Brand'

export default function AppShell() {
  const { pathname } = useLocation()

  return (
    <>
      <a className="skip-link" href="#main-content">
        Skip to main content
      </a>
      <div className="app-shell">
        <header className="site-header">
          <div className="site-header__inner">
            <Brand />
            <p className="prototype-label">
              <span aria-hidden="true" className="prototype-label__dot" />
              Banking accessibility prototype
            </p>
          </div>
        </header>

        {pathname !== '/' && (
          <nav aria-label="Screen preview navigation" className="stage-nav">
            <ol className="stage-nav__list">
              {applicationStages.map((stage, index) => {
                const isCurrent = stage.path === pathname

                return (
                  <li className="stage-nav__item" key={stage.path}>
                    <Link
                      aria-current={isCurrent ? 'step' : undefined}
                      className={`stage-nav__link${isCurrent ? ' is-current' : ''}`}
                      to={stage.path}
                    >
                      <span aria-hidden="true" className="stage-nav__number">
                        {index + 1}
                      </span>
                      <span>{stage.label}</span>
                    </Link>
                  </li>
                )
              })}
            </ol>
          </nav>
        )}

        <main className="main-content" id="main-content">
          <Outlet />
        </main>

        <footer className="site-footer">
          <p>Designed for clarity, dignity, and access.</p>
          <p>FormAI is a prototype. No application is submitted.</p>
        </footer>
      </div>
    </>
  )
}
