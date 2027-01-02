/** Opening the record of a notification: the bell, "Bildirimlerim" and the dashboard. */
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router'
import { ApiError } from '../../shared/api/client'
import { useToast } from '../../shared/ui/toast-context'
import { notificationKeys, notificationsApi, type NotificationItem } from './api'

export function useReadMutation<T>(mutationFn: (value: T) => Promise<void>) {
  const toast = useToast()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSettled: () => queryClient.invalidateQueries({ queryKey: notificationKeys.all }),
    onError: (error: Error) =>
      toast.show(error instanceof ApiError ? error.message : 'Bildirim güncellenemedi.', 'error'),
  })
}

/** Marks the notification as read and goes to `target` (see notificationTarget). */
export function useOpenRecord(onOpened?: () => void) {
  const navigate = useNavigate()
  const toast = useToast()
  const markRead = useReadMutation(notificationsApi.markRead)
  const open = async (item: NotificationItem, target: () => string | Promise<string>) => {
    if (!item.is_read) markRead.mutate(item)
    try {
      const path = await target()
      onOpened?.()
      void navigate(path)
    } catch (error) {
      toast.show(error instanceof ApiError ? error.message : 'Kayıt açılamadı.', 'error')
    }
  }
  return { open, markRead }
}
