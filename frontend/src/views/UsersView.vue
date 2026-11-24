<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import * as admin from '@/api/admin'
import * as notesApi from '@/api/notes'
import PageHeader from '@/components/PageHeader.vue'

const users = ref([])
const allowlist = ref({ env: [], owner: '', added: [] })
const keys = ref([])
const requests = ref([])
const ambient = reactive({ folders: '', maps: '', exclude_maps: '' })
const maps = ref([])
const newEmail = ref('')
const newKeyName = ref('')
const createdKey = ref(null)
const grantDraft = reactive({})
const message = ref('')
const index = ref(null)

async function loadAll() {
  const [u, a, k, r, s, m, i] = await Promise.allSettled([
    admin.listUsers(),
    admin.getAllowlist(),
    admin.listApiKeys(),
    admin.listAccessRequests(),
    admin.getAmbientScope(),
    notesApi.listMaps(),
    admin.indexStatus(),
  ])
  if (u.status === 'fulfilled') users.value = u.value.data
  if (a.status === 'fulfilled') allowlist.value = a.value.data
  if (k.status === 'fulfilled') keys.value = k.value.data
  if (r.status === 'fulfilled') requests.value = r.value.data
  if (s.status === 'fulfilled') {
    ambient.folders = s.value.data.folders.join(', ')
    ambient.maps = s.value.data.maps.join(', ')
    ambient.exclude_maps = s.value.data.exclude_maps.join(', ')
  }
  if (m.status === 'fulfilled') maps.value = m.value.data.maps
  if (i.status === 'fulfilled') index.value = i.value.data
}
onMounted(loadAll)

function flash(text) {
  message.value = text
  setTimeout(() => (message.value = ''), 3000)
}
async function act(fn, ok) {
  try {
    await fn()
    if (ok) flash(ok)
    await loadAll()
  } catch (e) {
    flash(e?.response?.data?.detail || 'Failed')
  }
}
function split(s) {
  return s
    .split(',')
    .map((x) => x.trim())
    .filter(Boolean)
}
const saveAmbient = () =>
  act(
    () =>
      admin.putAmbientScope({
        folders: split(ambient.folders),
        maps: split(ambient.maps),
        exclude_maps: split(ambient.exclude_maps),
      }),
    'Ambient scope saved'
  )
async function createKey() {
  try {
    const { data } = await admin.createApiKey(newKeyName.value.trim() || 'key')
    createdKey.value = data
    newKeyName.value = ''
    await loadAll()
  } catch (e) {
    flash(e?.response?.data?.detail || 'Failed')
  }
}
function draft(userId) {
  if (!grantDraft[userId]) grantDraft[userId] = { kind: 'map', value: '' }
  return grantDraft[userId]
}
const approvalDraft = reactive({})
function approval(requestId) {
  if (!approvalDraft[requestId]) approvalDraft[requestId] = { kind: 'folder', value: 'knowledge' }
  return approvalDraft[requestId]
}
const pendingRequests = computed(() => requests.value.filter((r) => r.status === 'open'))
const closedRequests = computed(() => requests.value.filter((r) => r.status !== 'open'))
</script>

<template>
  <div class="page">
    <PageHeader title="Users" subtitle="Allowlist, roles, grants, API keys and the ambient scope.">
      <button
        type="button"
        class="btn-ghost text-sm"
        @click="act(() => admin.rebuildIndex(), 'Index rebuilt')"
      >
        Rebuild index
      </button>
    </PageHeader>
    <p v-if="message" class="mb-3 rounded-lg bg-accent-600/10 px-3 py-2 text-sm">{{ message }}</p>
    <p v-if="index" class="mb-4 text-xs muted">
      Index: {{ index.notes }} notes, {{ index.links }} links ({{
        index.unresolved_links
      }}
      unresolved), built in {{ index.build_seconds }}s at {{ index.updated_at }}
    </p>

    <section>
      <h2 class="section-title">Users</h2>
      <div class="space-y-3">
        <div v-for="u in users" :key="u.id" class="card">
          <div class="flex flex-wrap items-center gap-2">
            <span class="font-medium">{{ u.email }}</span>
            <span v-if="u.display_name" class="text-sm muted">{{ u.display_name }}</span>
            <select
              class="input ml-auto w-auto py-1 text-sm"
              :value="u.role"
              :disabled="u.email === allowlist.owner"
              @change="act(() => admin.setRole(u.id, $event.target.value), 'Role updated')"
            >
              <option value="owner">owner</option>
              <option value="editor">editor</option>
              <option value="viewer">viewer</option>
            </select>
            <button
              v-if="u.email !== allowlist.owner"
              type="button"
              class="btn-ghost text-sm text-red-600"
              @click="act(() => admin.deleteUser(u.id), 'User removed')"
            >
              Remove
            </button>
          </div>
          <div v-if="u.role !== 'owner'" class="mt-2">
            <div class="flex flex-wrap gap-1.5">
              <span v-for="g in u.grants" :key="g.id" class="chip">
                <span class="muted">{{ g.kind }}</span> {{ g.value }}
                <button
                  type="button"
                  class="ml-1 muted hover:text-red-600"
                  @click="act(() => admin.removeGrant(u.id, g.id))"
                >
                  ×
                </button>
              </span>
              <span v-if="!u.grants.length" class="text-xs muted">No grants: sees nothing.</span>
            </div>
            <form
              class="mt-2 flex flex-wrap gap-2"
              @submit.prevent="
                act(
                  () => admin.addGrant(u.id, draft(u.id).kind, draft(u.id).value),
                  'Grant added'
                ).then(() => (draft(u.id).value = ''))
              "
            >
              <select v-model="draft(u.id).kind" class="input w-auto py-1 text-sm">
                <option value="map">map</option>
                <option value="folder">folder</option>
              </select>
              <input
                v-model="draft(u.id).value"
                class="input max-w-[14rem] py-1 text-sm"
                :placeholder="
                  draft(u.id).kind === 'map'
                    ? 'Map name, e.g. Vehicles'
                    : 'Folder, e.g. 03-diary/2026'
                "
                :list="draft(u.id).kind === 'map' ? 'map-names' : undefined"
              />
              <button type="submit" class="btn-primary py-1 text-sm">Grant</button>
            </form>
          </div>
        </div>
      </div>
      <datalist id="map-names">
        <option v-for="m in maps" :key="m.path" :value="m.name" />
      </datalist>
    </section>

    <section>
      <h2 class="section-title">Allowlist</h2>
      <div class="card">
        <p class="text-sm">
          <span class="muted">From the environment:</span> {{ allowlist.env.join(', ') || '—' }}
        </p>
        <div class="mt-2 flex flex-wrap gap-1.5">
          <span v-for="a in allowlist.added" :key="a.id" class="chip">
            {{ a.email }}
            <button
              type="button"
              class="ml-1 muted hover:text-red-600"
              @click="act(() => admin.removeAllowlist(a.id))"
            >
              ×
            </button>
          </span>
        </div>
        <form
          class="mt-2 flex gap-2"
          @submit.prevent="
            act(() => admin.addAllowlist(newEmail.trim()), 'Email allowed').then(
              () => (newEmail = '')
            )
          "
        >
          <input
            v-model="newEmail"
            type="email"
            class="input max-w-xs py-1 text-sm"
            placeholder="someone@gmail.com"
            required
          />
          <button type="submit" class="btn-primary py-1 text-sm">Allow</button>
        </form>
        <p class="mt-2 text-xs muted">
          New allowed accounts sign in as viewers and see nothing until you grant maps or folders.
        </p>
      </div>
    </section>

    <section>
      <h2 class="section-title">Access requests</h2>
      <div class="card">
        <p class="mb-2 text-xs muted">
          Approving makes the person an editor and gives them one grant (more can be added above).
        </p>
        <ul class="divide-y divide-paper-200 dark:divide-ink-700">
          <li
            v-for="r in pendingRequests"
            :key="r.id"
            class="flex flex-wrap items-center gap-2 py-2 text-sm"
            data-request
          >
            <span class="font-medium">{{ r.email }}</span>
            <span class="muted">{{ r.message || 'wants edit access' }}</span>
            <span class="text-xs muted">{{ r.created_at?.slice(0, 10) }}</span>
            <form
              class="ml-auto flex flex-wrap items-center gap-2"
              @submit.prevent="
                act(
                  () => admin.approveAccessRequest(r.id, approval(r.id).kind, approval(r.id).value),
                  'Request approved'
                )
              "
            >
              <select v-model="approval(r.id).kind" class="input w-auto py-1 text-xs">
                <option value="folder">folder</option>
                <option value="map">map</option>
              </select>
              <input
                v-model="approval(r.id).value"
                class="input max-w-[12rem] py-1 text-xs"
                :placeholder="approval(r.id).kind === 'map' ? 'Map name' : 'Folder'"
                :list="approval(r.id).kind === 'map' ? 'map-names' : undefined"
                required
              />
              <button type="submit" class="btn-primary py-1 text-xs" data-action="approve">
                Approve
              </button>
              <button
                type="button"
                class="btn-ghost py-1 text-xs"
                data-action="dismiss"
                @click="act(() => admin.dismissAccessRequest(r.id), 'Request dismissed')"
              >
                Dismiss
              </button>
            </form>
          </li>
          <li v-if="!pendingRequests.length" class="py-2 text-sm muted">No open requests.</li>
        </ul>
        <details v-if="closedRequests.length" class="mt-2 text-sm">
          <summary class="cursor-pointer muted">{{ closedRequests.length }} closed</summary>
          <ul class="divide-y divide-paper-200 dark:divide-ink-700">
            <li v-for="r in closedRequests" :key="r.id" class="flex items-center gap-2 py-1.5">
              <span>{{ r.email }}</span>
              <span class="muted">{{ r.message }}</span>
              <span class="ml-auto chip">{{ r.status }}</span>
            </li>
          </ul>
        </details>
      </div>
    </section>

    <section>
      <h2 class="section-title">API keys</h2>
      <div class="card">
        <div v-if="createdKey" class="mb-3 rounded-lg bg-amber-50 p-3 text-sm dark:bg-amber-950/40">
          <p class="font-medium">Copy this key now; it is shown once.</p>
          <code class="mt-1 block select-all break-all">{{ createdKey.key }}</code>
          <button type="button" class="btn-ghost mt-1 py-1 text-xs" @click="createdKey = null">
            Done
          </button>
        </div>
        <ul class="divide-y divide-paper-200 dark:divide-ink-700">
          <li v-for="k in keys" :key="k.id" class="flex items-center gap-2 py-2 text-sm">
            <span class="font-medium">{{ k.name }}</span>
            <code class="muted">{{ k.key_prefix }}…</code>
            <span class="chip">{{ k.scope }}</span>
            <span class="ml-auto text-xs muted">{{
              k.last_used_at ? `used ${k.last_used_at.slice(0, 10)}` : 'never used'
            }}</span>
            <button
              type="button"
              class="btn-ghost py-1 text-xs text-red-600"
              @click="act(() => admin.revokeApiKey(k.id), 'Key revoked')"
            >
              Revoke
            </button>
          </li>
          <li v-if="!keys.length" class="py-2 text-sm muted">No keys.</li>
        </ul>
        <form class="mt-2 flex gap-2" @submit.prevent="createKey">
          <input
            v-model="newKeyName"
            class="input max-w-xs py-1 text-sm"
            placeholder="Key name (e.g. ambient display)"
          />
          <button type="submit" class="btn-primary py-1 text-sm">Create ambient key</button>
        </form>
      </div>
    </section>

    <section>
      <h2 class="section-title">Ambient scope</h2>
      <form class="card space-y-2 text-sm" @submit.prevent="saveAmbient">
        <p class="muted">
          What an ambient API key may see: these folders and maps, minus notes in the excluded maps.
        </p>
        <label class="block"
          >Folders
          <input v-model="ambient.folders" class="input py-1" placeholder="knowledge, maps"
        /></label>
        <label class="block"
          >Maps <input v-model="ambient.maps" class="input py-1" placeholder="(none)"
        /></label>
        <label class="block"
          >Exclude maps
          <input
            v-model="ambient.exclude_maps"
            class="input py-1"
            placeholder="Health, Money, Documents"
        /></label>
        <button type="submit" class="btn-primary py-1">Save</button>
      </form>
    </section>
  </div>
</template>
