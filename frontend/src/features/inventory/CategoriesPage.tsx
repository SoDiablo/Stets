/**
 * Kategoriler tab of Stok Yönetimi - route /stok/kategoriler (FR-07).
 * Owner: Lina (Linassar) - [L2] #10, M2-LIN-02.
 *
 * Depo Sorumlusu adds and edits categories; Yönetici only reads. Teknik Personel has no
 * category screen (the area route allows it to read the stock list only). The Yönetici
 * may delete a category without products (#178).
 */
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { ApiError } from '../../shared/api/client'
import { usePermission } from '../../shared/hooks/useAuth'
import { Button, IconButton } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { EditIcon, PlusIcon } from '../../shared/ui/icons'
import { Page } from '../../shared/ui/Page'
import { EmptyState, ErrorState, ForbiddenState, Skeleton } from '../../shared/ui/States'
import { Table, type Column } from '../../shared/ui/Table'
import { useDeletable } from '../records/deletable'
import { DeleteRecord } from '../records/DeleteRecord'
import { categoriesApi, inventoryKeys, type Category } from './api'
import { CategoryFormModal } from './CategoryFormModal'
import { InventoryTabs } from './InventoryTabs'

const BREADCRUMB = [{ label: 'Stok Yönetimi' }, { label: 'Kategoriler' }]

type FormTarget = { mode: 'create' } | { mode: 'edit'; category: Category }

export function CategoriesPage() {
  const { hasRole } = usePermission()
  const canRead = hasRole('DEPO_SORUMLUSU', 'YONETICI')
  const canManage = hasRole('DEPO_SORUMLUSU')
  const [formTarget, setFormTarget] = useState<FormTarget | null>(null)

  const categories = useQuery({
    queryKey: inventoryKeys.categories,
    queryFn: ({ signal }) => categoriesApi.list(signal),
    enabled: canRead,
  })

  const deletable = useDeletable(
    'categories',
    categories.data?.map((category) => category.category_id),
  )

  if (!canRead) {
    return (
      <Page title="Kategoriler" breadcrumb={BREADCRUMB}>
        <Card>
          <ForbiddenState />
        </Card>
      </Page>
    )
  }

  const openCreate = () => setFormTarget({ mode: 'create' })

  const columns: Column<Category>[] = [
    { key: 'name', header: 'Kategori Adı', render: (category) => category.category_name },
    {
      key: 'description',
      header: 'Açıklama',
      render: (category) => category.description ?? '-',
    },
  ]
  if (canManage) {
    columns.push({
      key: 'actions',
      header: 'İşlemler',
      align: 'actions',
      render: (category) => (
        <IconButton
          label={`${category.category_name}: düzenle`}
          onClick={() => setFormTarget({ mode: 'edit', category })}
        >
          <EditIcon />
        </IconButton>
      ),
    })
  }

  if (deletable.size > 0) {
    columns.push({
      key: 'delete',
      header: 'İşlemler',
      align: 'actions',
      render: (category) => (
        <DeleteRecord
          kind="categories"
          id={category.category_id}
          name={category.category_name}
          listKey={inventoryKeys.categories}
          deletable={deletable}
        />
      ),
    })
  }

  let body
  if (categories.isPending) {
    body = <Skeleton lines={5} label="Kategoriler yükleniyor" />
  } else if (categories.isError) {
    body = (
      <ErrorState onRetry={() => void categories.refetch()}>
        {categories.error instanceof ApiError ? categories.error.message : undefined}
      </ErrorState>
    )
  } else if (categories.data.length === 0) {
    body = (
      <EmptyState
        title="Henüz kategori yok"
        action={
          canManage ? (
            <Button icon={<PlusIcon />} onClick={openCreate}>
              Yeni Kategori
            </Button>
          ) : undefined
        }
      >
        {canManage
          ? 'Ürünleri sınıflandırmak için ilk kategoriyi ekleyin.'
          : 'Kategoriler Depo Sorumlusu tarafından eklendiğinde burada görünür.'}
      </EmptyState>
    )
  } else {
    body = (
      <Table
        columns={columns}
        rows={categories.data}
        rowKey={(category) => category.category_id}
        caption="Kategori listesi"
      />
    )
  }

  return (
    <Page
      title="Kategoriler"
      breadcrumb={BREADCRUMB}
      actions={
        canManage ? (
          <Button icon={<PlusIcon />} onClick={openCreate}>
            Yeni Kategori
          </Button>
        ) : undefined
      }
    >
      <Card>
        <InventoryTabs active="kategoriler">{body}</InventoryTabs>
      </Card>

      {formTarget ? (
        <CategoryFormModal
          key={formTarget.mode === 'edit' ? formTarget.category.category_id : 'new'}
          category={formTarget.mode === 'edit' ? formTarget.category : undefined}
          onClose={() => setFormTarget(null)}
        />
      ) : null}
    </Page>
  )
}
