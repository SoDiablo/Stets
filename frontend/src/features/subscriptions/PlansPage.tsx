/** Abonelik Planları — /abonelik-planlari (#175). Yönetici and Teknik Personel; no delete: a plan
 * becomes Pasif and its subscriptions stay as they are. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { formatDate, todayIso } from '../../shared/format'
import { Badge } from '../../shared/ui/Badge'
import { Button } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { PlusIcon } from '../../shared/ui/icons'
import { Page } from '../../shared/ui/Page'
import { EmptyState, ErrorState, Skeleton } from '../../shared/ui/States'
import type { Tone } from '../../shared/ui/tone'
import { useToast } from '../../shared/ui/toast-context'
import { planKeys, plansApi, type Plan } from './plan-api'
import { PlanFace, PlanGrid } from './PlanCards'
import styles from './PlanCards.module.css'
import { PlanFormModal } from './PlanFormModal'
import { errorText } from './use-subscription-action'

function state(plan: Plan, today: string): [string, Tone] {
  if (!plan.is_active) return ['Pasif', 'neutral']
  if (plan.is_offered) return ['Aktif', 'success']
  return plan.available_from !== null && plan.available_from > today
    ? ['Henüz başlamadı', 'info']
    : ['Süresi doldu', 'warning']
}

function offer(plan: Plan): string {
  return plan.available_from && plan.available_until
    ? `${formatDate(plan.available_from)} – ${formatDate(plan.available_until)}`
    : 'Süresiz'
}

export function PlansPage() {
  const toast = useToast()
  const queryClient = useQueryClient()
  const [editing, setEditing] = useState<Plan | 'new' | null>(null)
  const plans = useQuery({
    queryKey: planKeys.list(false),
    queryFn: ({ signal }) => plansApi.list(false, signal),
  })
  const change = useMutation({
    mutationFn: (run: () => Promise<unknown>) => run(),
    onSuccess: () => toast.show('Planlar güncellendi.'),
    onError: (error) => toast.show(errorText(error), 'error'),
    onSettled: () => queryClient.invalidateQueries({ queryKey: planKeys.all }),
  })
  const move = (list: Plan[], from: number, to: number) => {
    const ids = list.map((plan) => plan.plan_id)
    ids.splice(to, 0, ...ids.splice(from, 1))
    change.mutate(() => plansApi.reorder(ids))
  }
  const today = todayIso()

  let body
  if (plans.isPending) {
    body = (
      <Card>
        <Skeleton lines={6} label="Planlar yükleniyor" />
      </Card>
    )
  } else if (plans.isError) {
    body = (
      <Card>
        <ErrorState onRetry={() => void plans.refetch()}>{errorText(plans.error)}</ErrorState>
      </Card>
    )
  } else if (plans.data.length === 0) {
    body = (
      <Card>
        <EmptyState title="Henüz plan yok">
          Abonelik tanımlamak için önce “Yeni Plan” ile bir kart ekleyin.
        </EmptyState>
      </Card>
    )
  } else {
    const list = plans.data
    body = (
      <PlanGrid>
        {list.map((plan, index) => {
          const [text, tone] = state(plan, today)
          return (
            <article
              key={plan.plan_id}
              className={styles.card}
              data-offered={plan.is_offered}
              aria-label={plan.name}
            >
              <PlanFace plan={plan} />
              <div className={styles.badges}>
                <Badge tone={tone}>{text}</Badge>
                <span>{offer(plan)}</span>
              </div>
              <div className={styles.actions}>
                <Button variant="ghost" onClick={() => setEditing(plan)}>
                  Düzenle
                </Button>
                <Button
                  variant="ghost"
                  disabled={change.isPending}
                  onClick={() =>
                    change.mutate(() =>
                      plansApi.update(plan.plan_id, { is_active: !plan.is_active }),
                    )
                  }
                >
                  {plan.is_active ? 'Pasife Al' : 'Aktif Et'}
                </Button>
                <span className={styles.order}>
                  <Button
                    variant="ghost"
                    aria-label={`${plan.name}: öne al`}
                    disabled={index === 0 || change.isPending}
                    onClick={() => move(list, index, index - 1)}
                  >
                    ←
                  </Button>
                  <Button
                    variant="ghost"
                    aria-label={`${plan.name}: sona doğru al`}
                    disabled={index === list.length - 1 || change.isPending}
                    onClick={() => move(list, index, index + 1)}
                  >
                    →
                  </Button>
                </span>
              </div>
            </article>
          )
        })}
      </PlanGrid>
    )
  }
  return (
    <Page
      title="Abonelik Planları"
      breadcrumb={[{ label: 'Abonelikler' }, { label: 'Abonelik Planları' }]}
      actions={
        <Button icon={<PlusIcon />} onClick={() => setEditing('new')}>
          Yeni Plan
        </Button>
      }
    >
      {body}
      {editing ? (
        <PlanFormModal plan={editing === 'new' ? null : editing} onClose={() => setEditing(null)} />
      ) : null}
    </Page>
  )
}
