/** QR Kapıları — /kapilar (P3-K4). Gate codes and the way into the gate reader. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { ApiError } from '../../shared/api/client'
import { formatDateTime } from '../../shared/format'
import { Button, LinkButton } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { ConfirmDialog } from '../../shared/ui/Modal'
import { Page } from '../../shared/ui/Page'
import { EmptyState, ErrorState, Skeleton } from '../../shared/ui/States'
import { useToast } from '../../shared/ui/toast-context'
import { saveFile } from '../reports/api'
import { useDeletable } from '../records/deletable'
import { DeleteRecord } from '../records/DeleteRecord'
import { accessApi, accessKeys, directionLabel, type AccessDirection, type GateArea } from './api'
import styles from './Access.module.css'

const DIRECTIONS: AccessDirection[] = ['GIRIS', 'CIKIS']

interface Gate {
  area: GateArea
  direction: AccessDirection
}

const pointOf = ({ area, direction }: Gate) => (direction === 'GIRIS' ? area.entry : area.exit)

export function GatesPage() {
  const toast = useToast()
  const queryClient = useQueryClient()
  const [renewing, setRenewing] = useState<Gate | null>(null)
  const areas = useQuery({
    queryKey: accessKeys.areas,
    queryFn: ({ signal }) => accessApi.areas(signal),
  })
  const deletable = useDeletable(
    'gates',
    areas.data?.flatMap((area) =>
      [area.entry, area.exit].flatMap((point) => point?.point_id ?? []),
    ),
  )
  const onError = (error: Error) =>
    toast.show(error instanceof ApiError ? error.message : 'İşlem tamamlanamadı.', 'error')
  const create = useMutation({
    mutationFn: ({ area, direction }: Gate) => accessApi.createPoint(area.facility_id, direction),
    onSuccess: (_point, gate) => {
      toast.show(
        `${gate.area.name}: ${directionLabel[gate.direction]} kodu oluşturuldu. Yeni kodu yazdırıp kapıya asın.`,
      )
      return queryClient.invalidateQueries({ queryKey: accessKeys.areas })
    },
    onError,
    onSettled: () => setRenewing(null),
  })
  const print = useMutation({
    mutationFn: (area: GateArea) => accessApi.pointsPdf(area.facility_id),
    onSuccess: saveFile,
    onError,
  })

  let body
  if (areas.isPending) {
    body = <Skeleton lines={5} label="Kapılar yükleniyor" />
  } else if (areas.isError) {
    body = (
      <ErrorState onRetry={() => void areas.refetch()}>
        {areas.error instanceof ApiError ? areas.error.message : undefined}
      </ErrorState>
    )
  } else if (areas.data.length === 0) {
    body = (
      <EmptyState title="QR etkin alan yok">
        QR ile giriş açılan alanların kapıları burada listelenir.
      </EmptyState>
    )
  } else {
    body = areas.data.map((area) => (
      <Card key={area.facility_id} title={area.name}>
        <div className={styles.gates}>
          {DIRECTIONS.map((direction) => {
            const gate = { area, direction }
            const point = pointOf(gate)
            const name = directionLabel[direction]
            return (
              <section key={direction} aria-label={`${area.name} ${name}`} className={styles.gate}>
                <h3>{name} kapısı</h3>
                <p>
                  {point
                    ? `Kod oluşturuldu: ${formatDateTime(point.created_at)}`
                    : 'Kapı kodu henüz oluşturulmadı.'}
                </p>
                <div className={styles.actions}>
                  <Button
                    variant="secondary"
                    disabled={create.isPending}
                    onClick={() => (point ? setRenewing(gate) : create.mutate(gate))}
                  >
                    {point ? 'Kodu Yenile' : 'Kod Oluştur'}
                  </Button>
                  <LinkButton to={`/kapilar/okuyucu/${area.facility_id}/${direction}`}>
                    Kapı Okuyucu
                  </LinkButton>
                  {point ? (
                    <DeleteRecord
                      kind="gates"
                      id={point.point_id}
                      name={`${area.name} ${name}`}
                      listKey={accessKeys.areas}
                      deletable={deletable}
                    />
                  ) : null}
                </div>
              </section>
            )
          })}
        </div>
        {area.entry || area.exit ? (
          <div className={styles.print}>
            <Button
              variant="secondary"
              disabled={print.isPending}
              onClick={() => print.mutate(area)}
            >
              Kapı Kodlarını Yazdır (PDF)
            </Button>
          </div>
        ) : null}
      </Card>
    ))
  }

  return (
    <Page title="QR Kapıları" breadcrumb={[{ label: 'QR Kapıları' }]}>
      {body}
      {renewing ? (
        <ConfirmDialog
          open
          title="Kapı kodu yenilensin mi?"
          confirmLabel="Kodu Yenile"
          onConfirm={() => create.mutate(renewing)}
          onCancel={() => setRenewing(null)}
          busy={create.isPending}
        >
          {renewing.area.name} {directionLabel[renewing.direction].toLocaleLowerCase('tr-TR')}{' '}
          kapısında asılı kod hemen geçersiz olur. Yeni kodu yazdırıp kapıya asmanız gerekir.
        </ConfirmDialog>
      ) : null}
    </Page>
  )
}
