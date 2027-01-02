/** Abonelik Planları — /abonelik-planlari (#175). Yönetici and Teknik Personel. A used
 * plan becomes Pasif and its subscriptions stay as they are; an unused one can be deleted (#178). */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { formatDate, todayIso } from '../../shared/format'
import { Badge } from '../../shared/ui/Badge'
import { Button } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { Checkbox } from '../../shared/ui/Field'
import { PlusIcon } from '../../shared/ui/icons'
import { Page } from '../../shared/ui/Page'
import { EmptyState, ErrorState, Skeleton } from '../../shared/ui/States'
import type { Tone } from '../../shared/ui/tone'
import { useToast } from '../../shared/ui/toast-context'
import { useDeletable } from '../records/deletable'
import { DeleteRecord } from '../records/DeleteRecord'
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
  const [passive, setPassive] = useState(false)
  const plans = useQuery({
    queryKey: planKeys.list(false),
    queryFn: ({ signal }) => plansApi.list(false, signal),
  })
  const deletable = useDeletable(
    'plans',
    plans.data?.map((plan) => plan.plan_id),
  )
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
    const shown = list.filter((plan) => passive || plan.is_active)
    // The order is kept for the whole list: move next to the neighbour that is on the screen.
    const moveNextTo = (plan: Plan, neighbour: Plan) =>
      move(list, list.indexOf(plan), list.indexOf(neighbour))
    body = (
      <PlanGrid>
        {shown.map((plan, index) => {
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
                <DeleteRecord
                  kind="plans"
                  id={plan.plan_id}
                  name={plan.name}
                  listKey={planKeys.all}
                  deletable={deletable}
                  onPassive={
                    plan.is_active
                      ? () =>
                          change.mutate(() => plansApi.update(plan.plan_id, { is_active: false }))
                      : undefined
                  }
                />
                <span className={styles.order}>
                  <Button
                    variant="ghost"
                    aria-label={`${plan.name}: öne al`}
                    disabled={index === 0 || change.isPending}
                    onClick={() => moveNextTo(plan, shown[index - 1])}
                  >
                    ←
                  </Button>
                  <Button
                    variant="ghost"
                    aria-label={`${plan.name}: sona doğru al`}
                    disabled={index === shown.length - 1 || change.isPending}
                    onClick={() => moveNextTo(plan, shown[index + 1])}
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
        <>
          <Checkbox
            label="Pasifleri göster"
            checked={passive}
            onChange={(event) => setPassive(event.target.checked)}
          />
          <Button icon={<PlusIcon />} onClick={() => setEditing('new')}>
            Yeni Plan
          </Button>
        </>
      }
    >
      {body}
      {editing ? (
        <PlanFormModal plan={editing === 'new' ? null : editing} onClose={() => setEditing(null)} />
      ) : null}
    </Page>
  )
}
