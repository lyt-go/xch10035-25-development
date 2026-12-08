<template>
  <section class="page">
    <header class="page-head">
      <div>
        <h2>保护档案 · 归档发布凭据</h2>
        <p class="page-desc">
          章节工作稿与已采用凭据分开管理：只有已签审章节能进入确认发布；发布快照冻结后，工作稿仍可独立修改并升版本。
        </p>
      </div>
    </header>

    <p v-if="errorMessage" class="error-text" role="alert">{{ errorMessage }}</p>

    <div class="table-scroll"><table class="data-table">
      <thead>
        <tr>
          <th>档案编号</th><th>古树编号</th><th>档案类型</th><th>档案版本</th>
          <th>当前状态</th><th>章节工作稿</th><th>发布凭据</th><th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in archives" :key="String(row.id)" :data-testid="`archive-row-${row.id}`">
          <td>{{ row['档案编号'] }}</td>
          <td>{{ row['古树编号'] }}</td>
          <td>{{ row['档案类型'] }}</td>
          <td>{{ row['档案版本'] }}</td>
          <td>{{ row.status }}</td>
          <td>
            <span
              v-for="ch in chapterMap[row.id] || []"
              :key="ch.code"
              class="chapter-chip"
              :class="ch.signed ? 'signed' : 'unsigned'"
            >
              {{ ch.code }} {{ ch.title }}{{ ch.signed ? '（已签审）' : '（未签审）' }}
            </span>
          </td>
          <td>
            <span v-for="pub in publicationMap[row.id] || []" :key="pub.id" class="link-tag">
              {{ pub['凭据编号'] }} · {{ pub['档案版本'] }} · {{ pub.status }}
            </span>
            <span v-if="!(publicationMap[row.id] || []).length" class="no-link">—</span>
          </td>
          <td>
            <button class="link" type="button" @click="openArchive(row)">章节与发布</button>
          </td>
        </tr>
      </tbody>
    </table></div>

    <div v-if="active" class="modal-backdrop" data-testid="archive-modal">
      <div class="modal wide">
        <h3>{{ active['档案编号'] }}（工作稿版本 {{ active['档案版本'] }}）</h3>

        <h4>章节工作稿</h4>
        <div class="table-scroll"><table class="data-table compact">
          <thead>
            <tr><th>章节</th><th>标题</th><th>内容</th><th>签审</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="ch in chapters" :key="ch.code">
              <td>{{ ch.code }}</td>
              <td>{{ ch.title || '—' }}</td>
              <td class="content-cell">{{ ch.content || '—' }}</td>
              <td>
                <span :class="ch.signed ? 'tag-ok' : 'tag-warn'">
                  {{ ch.signed ? `已签审·${ch.reviewer}` : '未签审' }}
                </span>
              </td>
              <td class="row-actions">
                <button class="link" type="button" @click="editChapter(ch)">编辑工作稿</button>
                <button class="link" type="button" @click="openSign(ch)" :disabled="ch.signed">
                  签审
                </button>
                <button class="link" type="button" @click="openTrace(ch)">追溯发布</button>
              </td>
            </tr>
          </tbody>
        </table></div>

        <div class="page-actions">
          <button class="btn" type="button" @click="openChapterForm()">新增章节</button>
        </div>

        <h4>确认发布（仅收录勾选的已签审章节）</h4>
        <div class="publish-box">
          <label v-for="ch in chapters" :key="`pick-${ch.code}`" class="pick-item">
            <input v-model="picked" type="checkbox" :value="ch.code" :disabled="!ch.signed" />
            <span :class="ch.signed ? '' : 'tag-warn'">
              {{ ch.code }} {{ ch.title }}{{ ch.signed ? '' : '（未签审不可选）' }}
            </span>
          </label>
          <label class="pick-item">
            发布人
            <input v-model="publisher" placeholder="如 施档案" />
          </label>
          <div class="page-actions">
            <button class="btn" type="button" data-testid="start-publication" @click="onStartPublication">
              发起确认发布
            </button>
            <button class="btn primary" type="button" data-testid="confirm-publication" @click="onConfirmPublication">
              确认发布
            </button>
            <button class="btn ghost" type="button" @click="reloadPublications">刷新凭据</button>
          </div>
        </div>

        <h4>归档发布凭据（冻结快照）</h4>
        <div class="table-scroll"><table class="data-table compact">
          <thead>
            <tr><th>凭据编号</th><th>档案版本</th><th>选入章节</th><th>发布人</th><th>发布时间</th><th>状态</th></tr>
          </thead>
          <tbody>
            <tr v-for="pub in publications" :key="pub.id">
              <td>{{ pub['凭据编号'] }}</td>
              <td>{{ pub['档案版本'] }}</td>
              <td>{{ (pub['选入章节'] || []).join('、') }}</td>
              <td>{{ pub['发布人'] }}</td>
              <td>{{ pub['发布时间'] || '—' }}</td>
              <td>
                <span :class="pub.status === '已发布' ? 'tag-ok' : 'tag-warn'">{{ pub.status }}</span>
              </td>
            </tr>
            <tr v-if="!publications.length">
              <td colspan="6" class="empty-state">暂无发布凭据</td>
            </tr>
          </tbody>
        </table></div>

        <div v-if="trace" class="trace-box">
          <h4>追溯：{{ trace.chapter.code }} 哪版哪一段进入现场</h4>
          <p>当前工作稿版本：{{ trace['工作稿版本'] }}，签审状态：{{ trace.chapter.signed ? '已签审' : '未签审' }}</p>
          <ul>
            <li v-for="item in trace.publications" :key="item.publication_id">
              {{ item['档案版本'] }} · {{ item['凭据编号'] }} · {{ item.status }} ·
              发布时间 {{ item['发布时间'] || '—' }}
              <div class="snapshot">快照内容：{{ item.snapshot?.content }}</div>
            </li>
            <li v-if="!trace.publications.length">该章节尚未进入任何发布凭据</li>
          </ul>
        </div>

        <div class="page-actions">
          <button class="btn" type="button" @click="active = null">关闭</button>
        </div>
      </div>
    </div>

    <div v-if="chapterForm" class="modal-backdrop">
      <form class="modal" @submit.prevent="onSaveChapter">
        <h3>{{ chapterForm.isNew ? '新增章节工作稿' : `编辑章节 ${chapterForm.code}` }}</h3>
        <label class="create-field">
          <span>章节代码</span>
          <input v-model="chapterForm.code" :disabled="!chapterForm.isNew" required />
        </label>
        <label class="create-field">
          <span>章节标题</span>
          <input v-model="chapterForm.title" required />
        </label>
        <label class="create-field">
          <span>章节内容</span>
          <textarea v-model="chapterForm.content" rows="4" required></textarea>
        </label>
        <p v-if="chapterForm.warn" class="error-text">{{ chapterForm.warn }}</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="chapterForm = null">取消</button>
          <button class="btn primary" type="submit">保存工作稿</button>
        </div>
      </form>
    </div>

    <div v-if="signForm" class="modal-backdrop">
      <form class="modal" @submit.prevent="onSign">
        <h3>签审章节 {{ signForm.code }}</h3>
        <p class="page-desc">签审后该章节才能进入确认发布；发布后再改工作稿须重新签审。</p>
        <label class="create-field">
          <span>审核人</span>
          <input v-model="signForm.reviewer" required />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="signForm = null">取消</button>
          <button class="btn primary" type="submit">确认签审</button>
        </div>
      </form>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import {
  confirmPublication,
  listChapters,
  listEntries,
  listPublications,
  saveChapter,
  signChapter,
  startPublication,
  traceChapter,
} from '@/api/backend-service'
import type { Chapter, EntryRow, Publication } from '@/api/backend-service'

const archives = ref<EntryRow[]>([])
const chapterMap = ref<Record<number, Chapter[]>>({})
const publicationMap = ref<Record<number, Publication[]>>({})
const active = ref<EntryRow | null>(null)
const chapters = ref<Chapter[]>([])
const publications = ref<Publication[]>([])
const picked = ref<string[]>([])
const publisher = ref('施档案')
const errorMessage = ref('')
const chapterForm = ref<({ code: string; title: string; content: string; isNew: boolean; warn: string }) | null>(null)
const signForm = ref<({ code: string; reviewer: string }) | null>(null)
const trace = ref<Awaited<ReturnType<typeof traceChapter>> | null>(null)

async function reload() {
  errorMessage.value = ''
  try {
    const page = await listEntries('archive_report')
    archives.value = page.items
    await Promise.all(archives.value.map(async (row) => {
      chapterMap.value[Number(row.id)] = await listChapters(Number(row.id))
      publicationMap.value[Number(row.id)] = await listPublications(Number(row.id))
    }))
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '档案读取失败'
  }
}

async function openArchive(row: EntryRow) {
  active.value = row
  trace.value = null
  await reloadChapters()
  await reloadPublications()
}

async function reloadChapters() {
  if (!active.value) return
  const id = Number(active.value.id)
  chapters.value = await listChapters(id)
  picked.value = picked.value.filter((code) =>
    chapters.value.some((ch) => ch.code === code && ch.signed),
  )
  const fresh = await listEntries('archive_report')
  active.value = fresh.items.find((row) => row.id === active.value?.id) ?? active.value
  chapterMap.value[id] = chapters.value
}

async function reloadPublications() {
  if (!active.value) return
  const id = Number(active.value.id)
  publications.value = await listPublications(id)
  publicationMap.value[id] = publications.value
}

function openChapterForm() {
  chapterForm.value = { code: '', title: '', content: '', isNew: true, warn: '' }
}

function editChapter(chapter: Chapter) {
  chapterForm.value = {
    code: chapter.code,
    title: chapter.title,
    content: chapter.content,
    isNew: false,
    warn: '该档案已有发布凭据：保存后工作稿升版本且须重新签审，已发布快照不变。',
  }
}

async function onSaveChapter() {
  if (!active.value || !chapterForm.value) return
  const result = await saveChapter(Number(active.value.id), chapterForm.value)
  if (!result.ok) {
    errorMessage.value = result.message
    return
  }
  chapterForm.value = null
  await reloadChapters()
}

function openSign(chapter: Chapter) {
  if (chapter.signed) return
  signForm.value = { code: chapter.code, reviewer: active.value?.['审核人'] ? String(active.value['审核人']) : '' }
}

async function onSign() {
  if (!active.value || !signForm.value) return
  const result = await signChapter(Number(active.value.id), signForm.value.code, signForm.value.reviewer)
  if (!result.ok) {
    errorMessage.value = result.message
    return
  }
  signForm.value = null
  await reloadChapters()
}

async function onStartPublication() {
  if (!active.value) return
  if (!picked.value.length) {
    errorMessage.value = '请至少勾选一个已签审章节'
    return
  }
  const result = await startPublication(Number(active.value.id), picked.value, publisher.value)
  errorMessage.value = result.ok ? '' : result.message
  await reloadPublications()
}

async function onConfirmPublication() {
  if (!active.value) return
  const result = await confirmPublication(Number(active.value.id))
  errorMessage.value = result.ok ? '' : result.message
  await reloadPublications()
  await reloadChapters()
}

async function openTrace(chapter: Chapter) {
  if (!active.value) return
  trace.value = await traceChapter(Number(active.value.id), chapter.code)
}

onMounted(reload)
</script>
