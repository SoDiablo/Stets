import { useEffect } from 'react'
import { useLocation } from 'react-router'

/** Scrolls to the element named in the URL hash (/arizalar#hurda-talepleri) once it is `ready`. */
export function useScrollToHash(ready: boolean) {
  const { hash } = useLocation()
  useEffect(() => {
    if (ready && hash) document.getElementById(hash.slice(1))?.scrollIntoView()
  }, [hash, ready])
}
