/**
 * Zimmet / İade — screen 9.4, route /zimmet.
 * Owner: Hussam (HUSSAM-ALSHARIF). Filled by: M2-HUS-01 … M2-HUS-06.
 * Replace the placeholder with the real screen; keep <Page> from shared/ui for the title.
 */
import { useCallback, useEffect, useState, type ChangeEvent, type KeyboardEvent } from 'react'
import { personsApi } from './api'
import type { Person, PersonType } from './api'
import { Page } from '../../shared/ui/Page'
import { Button } from '../../shared/ui/Button'
import { Input, Select } from '../../shared/ui/Field'

export function AssignmentsPage() {
  const [people, setPeople] = useState<Person[]>([])
  const [name, setName] = useState('')
  const [type, setType] = useState<PersonType>('PERSONEL')
  const [team, setTeam] = useState('')
  const [q, setQ] = useState('')
  const load = useCallback(
    () =>
      personsApi
        .list({ q: q || undefined, page: 1, page_size: 20 })
        .then((r) => setPeople(r.items))
        .catch(() => undefined),
    [q],
  )
  useEffect(() => {
    void load()
  }, [load])
  const create = async () => {
    if (!name.trim()) return
    await personsApi.create({
      full_name: name.trim(),
      person_type: type,
      team_unit: team || undefined,
    })
    setName('')
    setTeam('')
    await load()
  }
  const change = (setter: (value: string) => void) => (e: ChangeEvent<HTMLInputElement>) =>
    setter(e.target.value)
  const key = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') void load()
  }
  return (
    <Page
      title="Zimmet / İade"
      breadcrumb={[{ label: 'Zimmet / İade' }, { label: 'Kişiler' }]}
      wide
    >
      <section aria-labelledby="persons-title">
        <h2 id="persons-title">Kişiler</h2>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <Input
            aria-label="Kişi ara"
            placeholder="Kişi ara"
            value={q}
            onChange={change(setQ)}
            onKeyDown={key}
          />
          <Input
            aria-label="Ad soyad"
            placeholder="Ad Soyad"
            value={name}
            onChange={change(setName)}
          />
          <Select
            aria-label="Kişi türü"
            value={type}
            onChange={(e) => setType(e.target.value as PersonType)}
          >
            <option value="PERSONEL">Personel</option>
            <option value="SPORCU">Sporcu</option>
          </Select>
          <Input
            aria-label="Birim veya takım"
            placeholder="Birim / Takım"
            value={team}
            onChange={change(setTeam)}
          />
          <Button onClick={() => void create()}>Kişi Ekle</Button>
        </div>
        <table>
          <thead>
            <tr>
              <th>Ad Soyad</th>
              <th>Tür</th>
              <th>Birim / Takım</th>
              <th>Durum</th>
              <th>İşlem</th>
            </tr>
          </thead>
          <tbody>
            {people.map((person) => (
              <tr key={person.person_id}>
                <td>{person.full_name}</td>
                <td>{person.person_type === 'PERSONEL' ? 'Personel' : 'Sporcu'}</td>
                <td>{person.team_unit ?? '—'}</td>
                <td>{person.is_active ? 'Aktif' : 'Pasif'}</td>
                <td>
                  <Button
                    variant="ghost"
                    onClick={() =>
                      void personsApi.status(person.person_id, !person.is_active).then(load)
                    }
                  >
                    {person.is_active ? 'Pasife Al' : 'Aktifleştir'}
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </Page>
  )
}
