/**
 * Raporlar - screen 9.7, route /raporlar. Owner: Kusai (SoDiablo). UI-4 (#96).
 *
 * A read-only report screen with the tabs Stok Durumu, Stok Hareketleri, Zimmetler, Bakım,
 * Randevular and Abonelikler (P3-L5), Tahsilat (#182).
 * Each role sees only its own tabs (REPORT_TABS). "Yazdır" prints the open tab; the print
 * stylesheet hides the menu, the top bar and the filters' chrome. "PDF indir" and "Excel indir"
 * in each tab's toolbar download every row of the tab's filters (FR-41).
 */
import { useState, type ComponentType } from 'react'
import { formatDateTime } from '../../shared/format'
import { usePermission } from '../../shared/hooks/useAuth'
import { Button } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { Page } from '../../shared/ui/Page'
import { TabPanel, Tabs } from '../../shared/ui/Tabs'
import { REPORT_TABS, type ReportTab } from './api'
import { AssignmentReport } from './AssignmentReport'
import { CollectionReport } from './CollectionReport'
import { MaintenanceReport } from './MaintenanceReport'
import { MovementReport } from './MovementReport'
import { ReservationReport } from './ReservationReport'
import { StockReport } from './StockReport'
import { SubscriptionReport } from './SubscriptionReport'
import styles from './Reports.module.css'

const ID_PREFIX = 'rapor'

const PANELS: Record<ReportTab, ComponentType> = {
  stok: StockReport,
  hareketler: MovementReport,
  zimmetler: AssignmentReport,
  bakim: MaintenanceReport,
  randevular: ReservationReport,
  abonelikler: SubscriptionReport,
  tahsilat: CollectionReport,
}

export function ReportsPage() {
  const { hasRole } = usePermission()
  const tabs = REPORT_TABS.filter((tab) => hasRole(...tab.roles))
  const [chosen, setChosen] = useState<ReportTab | null>(null)
  const active = tabs.find((tab) => tab.key === chosen) ?? tabs[0]
  const Panel = active ? PANELS[active.key] : null

  return (
    <Page
      title="Raporlar"
      breadcrumb={[{ label: 'Raporlar' }]}
      actions={
        <span className={styles.noPrint}>
          <Button variant="secondary" onClick={() => window.print()}>
            Yazdır
          </Button>
        </span>
      }
    >
      {active && Panel ? (
        <Card>
          <div className={styles.noPrint}>
            <Tabs
              tabs={tabs.map(({ key, label }) => ({ key, label }))}
              value={active.key}
              onChange={setChosen}
              label="Rapor türleri"
              idPrefix={ID_PREFIX}
            />
          </div>
          <p className={styles.printTitle}>
            {active.label} raporu · {formatDateTime(new Date().toISOString())}
          </p>
          <TabPanel idPrefix={ID_PREFIX} tabKey={active.key}>
            <Panel key={active.key} />
          </TabPanel>
        </Card>
      ) : null}
    </Page>
  )
}
