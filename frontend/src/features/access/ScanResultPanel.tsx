/** The large green / red answer of a gate. */
import { photoPath } from '../members/api'
import { MemberPhoto } from '../members/MemberPhoto'
import type { ScanResult } from './api'
import styles from './Access.module.css'

export function ScanResultPanel({
  result,
  acceptedTitle,
}: {
  result: ScanResult
  acceptedTitle: string
}) {
  return (
    <div
      role="alert"
      className={`${styles.result} ${result.accepted ? styles.accepted : styles.refused}`}
    >
      <strong>{result.accepted ? acceptedTitle : 'Reddedildi'}</strong>
      {result.reason ? <span>{result.reason}</span> : null}
      {result.member_name && result.member_user_id ? (
        <span className={styles.photo}>
          <MemberPhoto
            path={photoPath(result.member_user_id)}
            name={result.member_name}
            size="large"
          />
        </span>
      ) : null}
      {result.member_name ? <span>{result.member_name}</span> : null}
      {result.member_phone ? <small>{result.member_phone}</small> : null}
      {result.facility_name ? <small>{result.facility_name}</small> : null}
    </div>
  )
}
