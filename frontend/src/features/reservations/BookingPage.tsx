/**
 * Randevu Al (P3-H1, #121): branş → alan → gün, then a free hour of the weekly table.
 * The member books at /randevularim/yeni, staff for a member at /randevular/yeni.
 */
import { useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router'
import { ApiError } from '../../shared/api/client'
import { formatDate } from '../../shared/format'
import { Button } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { DateInput, Field, Select } from '../../shared/ui/Field'
import { Page } from '../../shared/ui/Page'
import { EmptyState, ErrorState, Skeleton } from '../../shared/ui/States'
import { areaTypeLabel, SPORT_AREA_TYPES } from '../facilities/area-types'
import { reservationKeys, reservationsApi, type Slot } from './api'
import { BookingModal } from './BookingModal'
import { addDays } from '../maintenance/plan-schema'
import { todayIso } from '../maintenance/record-schema'
import styles from './Reservations.module.css'
import { readLastChoice, saveLastChoice } from './last-choice'
import { SlotGrid } from './SlotGrid'

const WEEK = 7

const messageOf = (error: unknown) => (error instanceof ApiError ? error.message : undefined)

export function BookingPage({ forMember }: { forMember: boolean }) {
  const navigate = useNavigate()
  const [last] = useState(() => (forMember ? readLastChoice() : null))
  const [sport, setSport] = useState(last?.sport ?? '')
  const [areaId, setAreaId] = useState(last?.areaId ?? '')
  const [start, setStart] = useState(last?.start ?? todayIso())
  const [picked, setPicked] = useState<Slot | null>(null)
  useEffect(() => {
    if (forMember) saveLastChoice({ sport, areaId, start })
  }, [forMember, sport, areaId, start])
  const listPath = forMember ? '/randevular' : '/randevularim'

  const areas = useQuery({
    queryKey: reservationKeys.areas,
    queryFn: ({ signal }) => reservationsApi.areas(signal),
  })
  const all = areas.data ?? []
  const sports = SPORT_AREA_TYPES.filter((type) => all.some((area) => area.area_type === type))
  const ofSport = all.filter((area) => area.area_type === sport)
  // A branch with one area needs no second choice.
  const area =
    ofSport.find((item) => String(item.facility_id) === areaId) ??
    (ofSport.length === 1 ? ofSport[0] : undefined)

  const slots = useQuery({
    queryKey: reservationKeys.slots(area?.facility_id ?? 0, start),
    queryFn: ({ signal }) => reservationsApi.slots(area?.facility_id ?? 0, start, signal),
    enabled: area !== undefined,
    // Keeps the old week on screen while the next one loads, but never another area's hours.
    placeholderData: (previous) =>
      previous?.facility_id === area?.facility_id ? previous : undefined,
  })
  const today = todayIso()
  const lastDay = slots.data?.last_day

  let table
  if (!area) {
    table = (
      <EmptyState title="Branş ve alan seçin">
        Seçtiğiniz alanın boş ve dolu saatleri burada görünür.
      </EmptyState>
    )
  } else if (slots.data) {
    table = (
      <div aria-busy={slots.isPlaceholderData || undefined} className={styles.results}>
        <SlotGrid table={slots.data} areaName={area.name} onPick={setPicked} />
      </div>
    )
  } else if (slots.isError) {
    table = (
      <ErrorState title="Saatler yüklenemedi" onRetry={() => void slots.refetch()}>
        {messageOf(slots.error)}
      </ErrorState>
    )
  } else {
    table = <Skeleton lines={8} label="Saatler yükleniyor" />
  }

  let body
  if (areas.isPending) {
    body = <Skeleton lines={4} label="Alanlar yükleniyor" />
  } else if (areas.isError) {
    body = (
      <ErrorState title="Alanlar yüklenemedi" onRetry={() => void areas.refetch()}>
        {messageOf(areas.error)}
      </ErrorState>
    )
  } else if (all.length === 0) {
    body = (
      <EmptyState title="Randevu alınabilecek alan yok">
        Şu anda kullanıma açık bir saha veya kort bulunmuyor. Daha sonra tekrar deneyin.
      </EmptyState>
    )
  } else {
    body = (
      <>
        <div className={styles.choices}>
          <Field label="Branş">
            <Select
              value={sport}
              onChange={(event) => {
                setSport(event.target.value)
                setAreaId('')
              }}
            >
              <option value="">Branş seçin</option>
              {sports.map((type) => (
                <option key={type} value={type}>
                  {areaTypeLabel[type]}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Alan">
            <Select
              value={area ? String(area.facility_id) : ''}
              disabled={!sport}
              onChange={(event) => setAreaId(event.target.value)}
            >
              <option value="">Alan seçin</option>
              {ofSport.map((item) => (
                <option key={item.facility_id} value={item.facility_id}>
                  {item.location ? `${item.name} (${item.location})` : item.name}
                </option>
              ))}
            </Select>
          </Field>
          <Field
            label="Başlangıç günü"
            hint={lastDay ? `En geç ${formatDate(lastDay)} seçilebilir.` : undefined}
          >
            <DateInput
              value={start}
              min={today}
              max={lastDay}
              disabled={!area}
              onChange={(event) => {
                // While a day is being typed, or outside the limit, the last week stays.
                const day = event.target.value
                if (day >= today && (!lastDay || day <= lastDay)) setStart(day)
              }}
            />
          </Field>
        </div>
        {area && lastDay ? (
          <div className={styles.weekNav}>
            <Button
              variant="secondary"
              disabled={start <= today}
              onClick={() => setStart([addDays(start, -WEEK), today].sort()[1])}
            >
              Önceki Hafta
            </Button>
            <Button
              variant="secondary"
              disabled={addDays(start, WEEK - 1) >= lastDay}
              // The last page still shows a full week.
              onClick={() => setStart([addDays(start, WEEK), addDays(lastDay, 1 - WEEK)].sort()[0])}
            >
              Sonraki Hafta
            </Button>
          </div>
        ) : null}
        {table}
      </>
    )
  }

  return (
    <Page
      title={forMember ? 'Üye İçin Randevu' : 'Randevu Al'}
      breadcrumb={[
        { label: forMember ? 'Randevular' : 'Randevularım', to: listPath },
        { label: forMember ? 'Üye İçin Randevu' : 'Randevu Al' },
      ]}
    >
      <Card>{body}</Card>
      {area && picked ? (
        <BookingModal
          area={area}
          slot={picked}
          forMember={forMember}
          onClose={() => setPicked(null)}
          onBooked={() => void navigate(listPath)}
        />
      ) : null}
    </Page>
  )
}
