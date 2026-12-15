/**
 * Raporlar - screen 9.7, route /raporlar. Owner: Kusai (SoDiablo). UI-4 (#96).
 *
 * A read-only report screen with four tabs: Stok Durumu, Stok Hareketleri, Zimmetler, Bakım.
 * Each role sees only its own tabs (REPORT_TABS). "Yazdır" prints the open tab; the print
 * stylesheet hides the menu, the top bar and the filters' chrome. PDF/Excel export (FR-39-41)
 * is postponed and the note at the top says so.
 */
import { useState, type ComponentType } from 'react'
import { formatDateTime } from '../../shared/format'
import { usePermission } from '../../shared/hooks/useAuth'
import { Button } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Page } from '../../shared/ui/Page'
import { TabPanel, Tabs } from '../../shared/ui/Tabs'
import { REPORT_TABS, type ReportTab } from './api'
import { AssignmentReport } from './AssignmentReport'
import { MaintenanceReport } from './MaintenanceReport'
import { MovementReport } from './MovementReport'
import { StockReport } from './StockReport'
import styles from './Reports.module.css'

const ID_PREFIX = 'rapor'

const PANELS: Record<ReportTab, ComponentType> = {
  stok: StockReport,
  hareketler: MovementReport,
  zimmetler: AssignmentReport,
  bakim: MaintenanceReport,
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
      <div className={styles.noPrint}>
        <InlineAlert tone="info" role="status">
          PDF ve Excel dışa aktarma sonraki sürümde eklenecek.
        </InlineAlert>
      </div>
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
