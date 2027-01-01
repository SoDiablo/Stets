import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { RouterProvider } from 'react-router'
import { ApiError } from '../shared/api/client'
import { OfflineBanner } from '../shared/pwa/OfflineBanner'
import { registerServiceWorker } from '../shared/pwa/service-worker'
import { ToastProvider } from '../shared/ui/Toast'
import { AuthProvider } from './AuthProvider'
import { createAppRouter } from './router'

function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        // 4xx answers will not change by retrying; network errors get one more try.
        retry: (failureCount, error) =>
          !(error instanceof ApiError && error.status >= 400) && failureCount < 1,
        refetchOnWindowFocus: false,
      },
    },
  })
}

export function App() {
  // Created once per app instance (not at module level, so tests get a fresh one).
  const [queryClient] = useState(createQueryClient)
  const [router] = useState(createAppRouter)
  useEffect(() => registerServiceWorker(router), [router])

  return (
    <QueryClientProvider client={queryClient}>
      <OfflineBanner />
      <ToastProvider>
        <AuthProvider>
          <RouterProvider router={router} />
        </AuthProvider>
      </ToastProvider>
    </QueryClientProvider>
  )
}
