import { Fragment, type ReactNode } from 'react'
import { Link } from 'react-router'

export interface Crumb {
  label: ReactNode
  to?: string
}

/** Library > Lectures > current page. The last crumb is the current page and is not a link. */
export function Breadcrumb({ crumbs }: { crumbs: Crumb[] }) {
  return (
    <nav aria-label="Breadcrumb" className="text-[13px]">
      <ol className="flex flex-wrap items-center gap-2">
        {crumbs.map((crumb, index) => {
          const last = index === crumbs.length - 1
          return (
            <Fragment key={index}>
              <li
                aria-current={last ? 'page' : undefined}
                className={last ? 'text-ink' : 'text-heading'}
              >
                {crumb.to && !last ? (
                  <Link to={crumb.to} className="underline underline-offset-2">
                    {crumb.label}
                  </Link>
                ) : (
                  crumb.label
                )}
              </li>
              {!last && (
                <li aria-hidden="true" className="text-muted">
                  ›
                </li>
              )}
            </Fragment>
          )
        })}
      </ol>
    </nav>
  )
}
