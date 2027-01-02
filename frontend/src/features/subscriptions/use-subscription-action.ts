/** One mutation on a subscription (#175): toast, and every screen that shows its money refreshes. */
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ApiError } from '../../shared/api/client'
import { useToast } from '../../shared/ui/toast-context'
import { dashboardKeys } from '../dashboard/api'
import { paymentKeys, SUBSCRIPTION_QUERIES } from './payment-api'

export const UNEXPECTED = 'Beklenmeyen bir hata oluştu.'

export function errorText(error: unknown): string {
  if (!(error instanceof ApiError)) return UNEXPECTED
  // A field message says more than "Girilen bilgiler geçersiz."
  return Object.values(error.fieldErrors)[0] ?? error.message
}

export function useSubscriptionAction<Body, Result>(
  action: (body: Body) => Promise<Result>,
  done: string,
  onDone?: (result: Result) => void,
) {
  const toast = useToast()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: action,
    onSuccess: (result) => {
      toast.show(done)
      onDone?.(result)
    },
    // Also after an error: somebody else may have changed the subscription.
    onSettled: () =>
      Promise.all(
        [SUBSCRIPTION_QUERIES, paymentKeys.all, dashboardKeys.summary].map((queryKey) =>
          queryClient.invalidateQueries({ queryKey }),
        ),
      ),
  })
}
