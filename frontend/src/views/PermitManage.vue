<template>
  <section class="page">
    <header class="page-head">
      <div>
        <h2>养护方案 · 开工许可与材料裁决</h2>
        <p class="page-desc">
          许可只能引用归档发布凭据中已发布的章节段；同方案互斥段已开工不可覆盖，未开工旧段随新许可失效，材料按裁决留用或退回。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn primary" type="button" @click="openPermitForm">凭凭据签发许可</button>
      </div>
    </header>

    <p v-if="errorMessage" class="error-text" role="alert">{{ errorMessage }}</p>

    <h3>凭证裁决视图</h3>
    <form class="filter-bar" @submit.prevent="loadDecision">
      <label class="filter-item">
        <span>方案编号</span>
        <input v-model="planCode" placeholder="如 CONS-0003" data-testid="decision-plan" />
      </label>
      <button class="btn" type="submit">查询裁决</button>
    </form>

    <div v-if="decision" class="decision-box">
      <p>
        方案 {{ decision['方案编号'] }}（{{ decision['方案状态'] }}）：
        可保留开工范围 <strong>{{ decision['可保留开工范围'].join('、') || '无' }}</strong>；
        需分段重新办理 <strong>{{ decision['需分段重新办理'].join('、') || '无' }}</strong>；
        待退回材料 <strong>{{ decision['待退回材料'].join('、') || '无' }}</strong>
      </p>
      <div class="table-scroll"><table class="data-table compact">
        <thead>
          <tr><th>章节段</th><th>所属许可</th><th>段状态</th><th>凭据/版本</th><th>失效原因</th></tr>
        </thead>
        <tbody>
          <tr v-for="seg in decision.segments" :key="String(seg['章节代码'])">
            <td>{{ seg['章节代码'] }} {{ seg['章节标题'] }}</td>
            <td>{{ seg['许可编号'] }}</td>
            <td>
              <span :class="seg['段状态'] === '失效' ? 'tag-warn' : 'tag-ok'">{{ seg['段状态'] }}</span>
            </td>
            <td>{{ seg['发布凭据编号'] }} · {{ seg['档案版本'] }}</td>
            <td>{{ seg['失效原因'] || '—' }}</td>
          </tr>
        </tbody>
      </table></div>
      <div class="table-scroll"><table class="data-table compact">
        <thead>
          <tr><th>领用编号</th><th>许可</th><th>章节</th><th>材料</th><th>数量</th><th>状态</th><th>处置建议</th></tr>
        </thead>
        <tbody>
          <tr v-for="m in decision.materials" :key="m['领用编号']">
            <td>{{ m['领用编号'] }}</td>
            <td>{{ m['许可编号'] }}</td>
            <td>{{ m['章节代码'] }}</td>
            <td>{{ m['材料名称'] }}</td>
            <td>{{ m['数量'] }}</td>
            <td>
              <span :class="m['状态'] === '已退回' ? 'tag-ok' : 'tag-warn'">{{ m['状态'] }}</span>
            </td>
            <td>{{ m['处置建议'] }}</td>
          </tr>
        </tbody>
      </table></div>
      <p v-if="decision['未签审章节'].length" class="error-text">
        未签审工作稿（不能进入正式许可）：
        <span v-for="u in decision['未签审章节']" :key="`${u['档案编号']}-${u['章节代码']}`" class="chapter-chip unsigned">
          {{ u['档案编号'] }}·{{ u['章节代码'] }} {{ u['章节标题'] }}
        </span>
      </p>
    </div>

    <h3>开工许可</h3>
    <div class="table-scroll"><table class="data-table">
      <thead>
        <tr><th>许可编号</th><th>方案</th><th>凭据</th><th>版本</th><th>状态</th><th>章节段</th><th>操作</th></tr>
      </thead>
      <tbody>
        <tr v-for="permit in permits" :key="String(permit.id)">
          <td>{{ permit['许可编号'] }}</td>
          <td>{{ permit['方案编号'] }}</td>
          <td>{{ permit['发布凭据编号'] }}</td>
          <td>{{ permit['档案版本'] }}</td>
          <td>
            <span :class="permit.status === '失效' ? 'tag-warn' : 'tag-ok'">{{ permit.status }}</span>
          </td>
          <td>
            <span v-for="seg in permitSegments(permit)" :key="seg.code" class="chapter-chip"
                  :class="seg.status === '已开工' ? 'signed' : seg.status === '失效' ? 'unsigned' : ''">
              {{ seg.code }} {{ seg.title }}（{{ seg.status }}）
            </span>
          </td>
          <td class="row-actions">
            <button class="link" type="button" :disabled="permit.status === '失效'"
                    @click="openStartForm(permit)">章节段开工</button>
            <button class="link" type="button" :disabled="permit.status === '失效'"
                    @click="openMaterialForm(permit)">登记领料</button>
          </td>
        </tr>
      </tbody>
    </table></div>

    <h3>材料领用与退回</h3>
    <div class="table-scroll"><table class="data-table">
      <thead>
        <tr>
          <th>领用编号</th><th>许可</th><th>章节</th><th>材料</th><th>数量</th>
          <th>领用人</th><th>状态</th><th>退回日期</th><th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="m in materials" :key="String(m.id)">
          <td>{{ m['领用编号'] }}</td>
          <td>{{ m['许可编号'] }}</td>
          <td>{{ m['章节代码'] }} {{ m['章节标题'] }}</td>
          <td>{{ m['材料名称'] }}</td>
          <td>{{ m['数量'] }}</td>
          <td>{{ m['领用人'] }}</td>
          <td>
            <span :class="m.status === '已退回' ? 'tag-ok' : 'tag-warn'">{{ m.status }}</span>
          </td>
          <td>{{ m['退回日期'] || '—' }}</td>
          <td class="row-actions">
            <button class="link" type="button" :disabled="m.status === '已退回'"
                    @click="onReturn(m)">办理退回</button>
          </td>
        </tr>
      </tbody>
    </table></div>

    <div v-if="permitForm" class="modal-backdrop" data-testid="permit-modal">
      <form class="modal wide" @submit.prevent="onOpenPermit">
        <h3>凭归档发布凭据签发开工许可</h3>
        <label class="create-field">
          <span>养护方案编号</span>
          <input v-model="permitForm.plan_code" required list="plan-codes" />
          <datalist id="plan-codes">
            <option v-for="p in plans" :key="String(p.id)" :value="String(p['方案编号'])"></option>
          </datalist>
        </label>
        <label class="create-field">
          <span>归档发布凭据</span>
          <select v-model.number="permitForm.publication_id" required @change="onPickPublication">
            <option :value="0" disabled>请选择已发布凭据</option>
            <option v-for="pub in publishedPubs" :key="pub.id" :value="pub.id">
              {{ pub['凭据编号'] }} · {{ pub['档案编号'] }} · {{ pub['档案版本'] }} ·
              章节 {{ (pub['选入章节'] || []).join('、') }}
            </option>
          </select>
        </label>
        <label class="create-field">
          <span>选入许可的章节段（仅已发布章节可选）</span>
          <span v-for="code in selectableCodes" :key="code" class="pick-item">
            <input v-model="permitForm.chapter_codes" type="checkbox" :value="code" />
            {{ code }}
          </span>
          <span v-if="!selectableCodes.length" class="tag-warn">该凭据没有可选章节</span>
        </label>
        <label class="create-field">
          <span>养护员</span>
          <input v-model="permitForm.keeper" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="permitForm = null">取消</button>
          <button class="btn primary" type="submit">签发许可</button>
        </div>
      </form>
    </div>

    <div v-if="startForm" class="modal-backdrop">
      <form class="modal" @submit.prevent="onStart">
        <h3>许可 {{ startForm.permit['许可编号'] }} 章节段开工</h3>
        <label v-for="seg in permitSegments(startForm.permit)" :key="seg.code" class="pick-item">
          <input v-model="startForm.codes" type="checkbox" :value="seg.code"
                 :disabled="seg.status === '失效'" />
          <span :class="seg.status === '失效' ? 'tag-warn' : ''">
            {{ seg.code }} {{ seg.title }}（{{ seg.status }}）
          </span>
        </label>
        <label class="create-field">
          <span>开工时间（留空取当前时间）</span>
          <input v-model="startForm.start_time" placeholder="2026-12-07 08:00" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="startForm = null">取消</button>
          <button class="btn primary" type="submit">确认开工</button>
        </div>
      </form>
    </div>

    <div v-if="materialForm" class="modal-backdrop">
      <form class="modal" @submit.prevent="onCreateMaterial">
        <h3>许可 {{ materialForm.permit['许可编号'] }} 登记领料</h3>
        <label class="create-field">
          <span>章节段</span>
          <select v-model="materialForm.chapter_code" required>
            <option v-for="seg in validSegments(materialForm.permit)" :key="seg.code" :value="seg.code">
              {{ seg.code }} {{ seg.title }}
            </option>
          </select>
        </label>
        <label class="create-field">
          <span>材料名称</span>
          <input v-model="materialForm.material_name" required />
        </label>
        <label class="create-field">
          <span>数量</span>
          <input v-model="materialForm.quantity" placeholder="如 20卷" />
        </label>
        <label class="create-field">
          <span>领用人</span>
          <input v-model="materialForm.keeper" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="materialForm = null">取消</button>
          <button class="btn primary" type="submit">登记领用</button>
        </div>
      </form>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  createRequisition,
  getPermitDecision,
  listEntries,
  openPermit,
  returnMaterial,
  startPermitSegments,
} from '@/api/backend-service'
import type { EntryRow, PermitDecision, PermitSegment, Publication } from '@/api/backend-service'

type PermitRow = EntryRow & { 章节段?: PermitSegment[] }

const plans = ref<EntryRow[]>([])
const publications = ref<Publication[]>([])
const permits = ref<PermitRow[]>([])
const materials = ref<EntryRow[]>([])
const decision = ref<PermitDecision | null>(null)
const planCode = ref('CONS-0003')
const errorMessage = ref('')

const permitForm = ref<{
  plan_code: string
  publication_id: number
  chapter_codes: string[]
  keeper: string
} | null>(null)
const startForm = ref<{ permit: PermitRow; codes: string[]; start_time: string } | null>(null)
const materialForm = ref<{
  permit: PermitRow
  chapter_code: string
  material_name: string
  quantity: string
  keeper: string
} | null>(null)

const publishedPubs = computed(() =>
  publications.value.filter((pub) => pub.status === '已发布'),
)
const selectableCodes = computed(() => {
  const pub = publishedPubs.value.find((p) => p.id === permitForm.value?.publication_id)
  return pub ? pub['选入章节'] || [] : []
})

function permitSegments(permit: EntryRow): PermitSegment[] {
  return (permit as PermitRow)['章节段'] || []
}

function validSegments(permit: EntryRow): PermitSegment[] {
  return permitSegments(permit).filter((seg) => seg.status !== '失效')
}

async function reload() {
  const [planPage, pubPage, permitPage, materialPage] = await Promise.all([
    listEntries('conserve_plan'),
    listEntries('archive_publication'),
    listEntries('conserve_permit'),
    listEntries('material_requisition'),
  ])
  plans.value = planPage.items
  publications.value = pubPage.items as Publication[]
  permits.value = permitPage.items as PermitRow[]
  materials.value = materialPage.items
}

async function loadDecision() {
  errorMessage.value = ''
  try {
    decision.value = await getPermitDecision(planCode.value.trim())
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '裁决查询失败'
  }
}

function openPermitForm() {
  permitForm.value = { plan_code: planCode.value || '', publication_id: 0, chapter_codes: [], keeper: '' }
}

function onPickPublication() {
  if (permitForm.value) permitForm.value.chapter_codes = []
}

async function onOpenPermit() {
  if (!permitForm.value) return
  const result = await openPermit(permitForm.value)
  if (!result.ok) {
    errorMessage.value = result.message
    return
  }
  errorMessage.value = ''
  permitForm.value = null
  await reload()
  if (planCode.value) await loadDecision()
}

function openStartForm(permit: PermitRow) {
  startForm.value = {
    permit,
    codes: validSegments(permit).filter((s) => s.status === '待开工').map((s) => s.code),
    start_time: '',
  }
}

async function onStart() {
  if (!startForm.value) return
  const result = await startPermitSegments(
    Number(startForm.value.permit.id),
    startForm.value.codes,
    startForm.value.start_time,
  )
  if (!result.ok) {
    errorMessage.value = result.message
    return
  }
  errorMessage.value = ''
  startForm.value = null
  await reload()
}

function openMaterialForm(permit: PermitRow) {
  const first = validSegments(permit)[0]
  materialForm.value = {
    permit,
    chapter_code: first?.code || '',
    material_name: '',
    quantity: '',
    keeper: String(permit['养护人'] || ''),
  }
}

async function onCreateMaterial() {
  if (!materialForm.value) return
  const result = await createRequisition({
    permit_id: Number(materialForm.value.permit.id),
    chapter_code: materialForm.value.chapter_code,
    material_name: materialForm.value.material_name,
    quantity: materialForm.value.quantity,
    keeper: materialForm.value.keeper,
  })
  if (!result.ok) {
    errorMessage.value = result.message
    return
  }
  errorMessage.value = ''
  materialForm.value = null
  await reload()
}

async function onReturn(row: EntryRow) {
  const result = await returnMaterial(Number(row.id))
  if (!result.ok) {
    errorMessage.value = result.message
    return
  }
  await reload()
  if (decision.value) await loadDecision()
}

onMounted(async () => {
  await reload()
  await loadDecision()
})
</script>
