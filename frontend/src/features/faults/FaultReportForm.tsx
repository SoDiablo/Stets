/**
 * "Arıza Bildirimi Oluştur" (screen 9.6, left column) — FR-33, FR-35. Every role reports faults.
 * Owner: Hilana (hilananassar) — [F5] #21.
 *
 * The target select lists facilities and (from Lina's inventory) active equipment. For equipment
 * the affected quantity is required; for a warehouse item it moves to faulty stock on save.
 */
import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useId, useRef, useState } from 'react'
import { useForm, useWatch, Controller } from 'react-hook-form'
import { ApiError } from '../../shared/api/client'
import { faultSeverityLabel } from '../../shared/labels/tr'
import { Button } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { Field, Select, Textarea } from '../../shared/ui/Field'
import { NumberField } from '../../shared/ui/NumberField'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { useToast } from '../../shared/ui/toast-context'
import { facilitiesApi, facilityKeys } from '../facilities/api'
import {
  FAULT_SEVERITIES,
  ROOM_FAULT_DEGREES,
  type AlternativeRoom,
  faultKeys,
  faultsApi,
  roomFaultDegreeLabel,
} from './api'
import {
  faultFormSchema,
  toFaultBody,
  type FaultFormInput,
  type FaultFormValues,
} from './fault-schema'
import styles from './Faults.module.css'

const FACILITY_OPTIONS = { q: '', status: '', availableOnly: false, page: 1 } as const
const EMPTY: FaultFormInput = {
  target: '',
  description: '',
  severity: 'ORTA',
  affected_qty: '',
  room_fault_degree: '',
}
const DEGREE_REQUIRED = 'Soyunma odası arızası için derece seçin: Küçük veya Büyük.'

interface BigRoomFault {
  roomName: string
  alternatives: AlternativeRoom[]
  /** #133: set when no room was left and the sport area was closed until the end of today. */
  postponedCount: number | null
}

/** Kusai (#133): the message after the sport area was closed for the rest of today. */
function postponedMessage(count: number): string {
  return `${count} randevu ertelendi. Onarım daha uzun sürerse Kapanışlar sekmesinden daha uzun bir kapanış ekleyin.`
}

/** The open changing rooms of the same sport area, after a Büyük room fault. */
function AlternativeRooms({ fault }: { fault: BigRoomFault }) {
  const box = useRef<HTMLDivElement>(null)
  // On a phone the form's top is off screen when "Arıza Bildir" is pressed.
  useEffect(() => {
    box.current?.scrollIntoView?.({ block: 'nearest', behavior: 'smooth' })
  }, [fault])
  // Not "the room was closed": a room already in Bakımda or Kapalı keeps its status.
  const closed = `${fault.roomName} için büyük arıza bildirildi. `
  return (
    <div ref={box}>
      {fault.alternatives.length === 0 ? (
        <InlineAlert tone="warning" title={closed} role="status">
          Bu alanda kullanıma açık başka soyunma odası yok.
          {fault.postponedCount !== null ? (
            <span className={styles.postponed}>{postponedMessage(fault.postponedCount)}</span>
          ) : null}
        </InlineAlert>
      ) : (
        <InlineAlert tone="info" title={closed}>
          Kullanılabilecek soyunma odaları:
          <ul className={styles.alternatives} aria-label="Alternatif soyunma odaları">
            {fault.alternatives.map((room) => (
              <li key={room.facility_id}>{room.name}</li>
            ))}
          </ul>
        </InlineAlert>
      )}
    </div>
  )
}

export function FaultReportForm() {
  const formId = useId()
  const toast = useToast()
  const queryClient = useQueryClient()
  const [failure, setFailure] = useState<ApiError | null>(null)
  const [bigRoomFault, setBigRoomFault] = useState<BigRoomFault | null>(null)

  const facilities = useQuery({
    queryKey: [...facilityKeys.list(FACILITY_OPTIONS), 'all'],
    queryFn: ({ signal }) => facilitiesApi.list(FACILITY_OPTIONS, signal, 100),
  })
  const equipment = useQuery({
    queryKey: faultKeys.equipment,
    queryFn: ({ signal }) => faultsApi.equipment(signal),
    retry: false,
  })

  const {
    register,
    control,
    handleSubmit,
    reset,
    setError,
    setFocus,
    formState: { errors },
  } = useForm<FaultFormInput, unknown, FaultFormValues>({
    resolver: zodResolver(faultFormSchema),
    defaultValues: EMPTY,
  })
  const target = useWatch({ control, name: 'target' })
  const forEquipment = target.startsWith('EKIPMAN:')
  // P3-Hi4 (#133): a changing-room fault needs a degree.
  const forRoom =
    target.startsWith('SAHA:') &&
    facilities.data?.items.some(
      (item) => `SAHA:${item.facility_id}` === target && item.area_type === 'SOYUNMA_ODASI',
    ) === true

  const save = useMutation({
    mutationFn: (values: FaultFormValues) => faultsApi.create(toFaultBody(values, forRoom)),
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: faultKeys.all })
      void queryClient.invalidateQueries({ queryKey: facilityKeys.all })
      toast.show(`Arıza bildirildi. Arıza no: ${saved.fault_id}.`)
      // Kusai (#133 follow-up): after a Büyük changing-room fault, show the reporter the open
      // rooms of the same sport area. Nothing for a Küçük or any other fault.
      setBigRoomFault(
        saved.room_fault_degree === 'BUYUK'
          ? {
              roomName: saved.facility_name ?? '',
              alternatives: saved.alternative_rooms ?? [],
              postponedCount: saved.postponed_count ?? null,
            }
          : null,
      )
      reset(EMPTY)
    },
    onError: (error) => {
      const apiError =
        error instanceof ApiError
          ? error
          : new ApiError(0, { code: 'UNKNOWN', message: 'Beklenmeyen bir hata oluştu.' })
      const fields = apiError.fieldErrors
      const mapped: [keyof FaultFormInput, string][] = []
      for (const name of ['equipment_id', 'facility_id'] as const) {
        if (fields[name]) mapped.push(['target', fields[name]])
      }
      for (const name of [
        'description',
        'severity',
        'affected_qty',
        'room_fault_degree',
      ] as const) {
        if (fields[name]) mapped.push([name, fields[name]])
      }
      if (mapped.length > 0) {
        for (const [name, message] of mapped) setError(name, { message })
        setFocus(mapped[0][0])
        return
      }
      setFailure(apiError)
    },
  })

  return (
    <Card className={styles.formCard}>
      <h2 className={styles.cardTitle}>Arıza Bildirimi Oluştur</h2>
      <form
        id={formId}
        className={styles.form}
        noValidate
        onSubmit={handleSubmit((values) => {
          setFailure(null)
          setBigRoomFault(null)
          if (forRoom && !values.room_fault_degree) {
            setError('room_fault_degree', { message: DEGREE_REQUIRED })
            setFocus('room_fault_degree')
            return
          }
          save.mutate(values)
        })}
      >
        {failure ? (
          <InlineAlert tone="danger" title="Arıza bildirilemedi. " rule={failure.rule}>
            {failure.message}
          </InlineAlert>
        ) : null}
        {bigRoomFault ? <AlternativeRooms fault={bigRoomFault} /> : null}

        <Field
          label="Ekipman / Saha seçin"
          error={errors.target?.message}
          hint={
            equipment.isError ? 'Ekipman listesi şu anda alınamıyor; saha seçilebilir.' : undefined
          }
        >
          <Select {...register('target')}>
            <option value="">Seçin</option>
            <optgroup label="Sahalar">
              {facilities.data?.items.map((item) => (
                <option key={item.facility_id} value={`SAHA:${item.facility_id}`}>
                  {item.name}
                </option>
              ))}
            </optgroup>
            {equipment.data && equipment.data.items.length > 0 ? (
              <optgroup label="Ekipmanlar">
                {equipment.data.items.map((item) => (
                  <option key={item.equipment_id} value={`EKIPMAN:${item.equipment_id}`}>
                    {item.serial_no ? `${item.name} (${item.serial_no})` : item.name}
                  </option>
                ))}
              </optgroup>
            ) : null}
          </Select>
        </Field>

        <Field label="Arıza açıklaması" error={errors.description?.message}>
          <Textarea rows={4} {...register('description')} />
        </Field>

        <Field label="Öncelik" error={errors.severity?.message}>
          <Select {...register('severity')}>
            {FAULT_SEVERITIES.map((severity) => (
              <option key={severity} value={severity}>
                {faultSeverityLabel[severity]}
              </option>
            ))}
          </Select>
        </Field>

        {forRoom ? (
          <Field
            label="Arıza derecesi"
            error={errors.room_fault_degree?.message}
            hint="Büyük arızada oda kullanıma kapatılır."
          >
            <Select {...register('room_fault_degree')}>
              <option value="">Derece seçin</option>
              {ROOM_FAULT_DEGREES.map((degree) => (
                <option key={degree} value={degree}>
                  {roomFaultDegreeLabel[degree]}
                </option>
              ))}
            </Select>
          </Field>
        ) : null}

        {/* UI-6 / F1: the shared quantity input. */}
        <Controller
          control={control}
          name="affected_qty"
          render={({ field }) => (
            <NumberField
              label="Etkilenen miktar"
              ariaLabel="Etkilenen miktar"
              value={field.value}
              onChange={field.onChange}
              error={errors.affected_qty?.message}
              hint={
                forEquipment
                  ? 'Ekipman seçildiğinde zorunludur; arızalı stoğa ayrılır.'
                  : 'Saha seçildiğinde gerekmez.'
              }
              disabled={!forEquipment}
              min={1}
              clampOnBlur={false}
            />
          )}
        />

        <Button type="submit" busy={save.isPending} busyText="Gönderiliyor…" block>
          Arıza Bildir
        </Button>
      </form>
    </Card>
  )
}
