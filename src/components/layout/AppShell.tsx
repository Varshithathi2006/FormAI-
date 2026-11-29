import { Link, Outlet, useLocation } from 'react-router-dom'
import { applicationStages } from '../../constants/applicationStages'
import { text } from '../../constants/copy'
import { useExperience } from '../../context/ExperienceContext'
import Brand from '../common/Brand'

export default function AppShell() {
  const { pathname } = useLocation()
  const { language } = useExperience()

  return (
    <>
      <a className="skip-link" href="#main-content">
        {text(language, 'skip')}
      </a>
      <div className="app-shell">
        <header className="site-header">
          <div className="site-header__inner">
            <Brand />
            <p className="prototype-label">
              <span aria-hidden="true" className="prototype-label__dot" />
              {text(language, 'prototype')}
            </p>
          </div>
        </header>

        {pathname !== '/' && (
          <nav aria-label={text(language, 'stageNavigation')} className="stage-nav">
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
                      <span>
                        {stage.path === '/' ? text(language, 'stageWelcome')
                          : stage.path === '/consent' ? text(language, 'stageConsent')
                            : stage.path === '/application' ? text(language, 'stageApplication')
                              : stage.path === '/review' ? text(language, 'stageReview')
                                : text(language, 'stageCompletion')}
                      </span>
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
          <p>{text(language, 'footerAccess')}</p>
          <p>{text(language, 'footerPrototype')}</p>
        </footer>
      </div>
    </>
  )
}
