import { ref, watch } from 'vue'
import * as notesApi from '@/api/notes'

/** Debounced typeahead search state shared by the search page and the command palette. */
export function useSearch({ delay = 120, limit = 12 } = {}) {
  const query = ref('')
  const results = ref([])
  const loading = ref(false)
  const params = ref({})
  let timer = null
  let seq = 0

  async function run() {
    const q = query.value.trim()
    if (!q) {
      results.value = []
      loading.value = false
      return
    }
    const mine = ++seq
    loading.value = true
    try {
      const { data } = await notesApi.search(q, { limit, ...params.value })
      if (mine === seq) results.value = data.results
    } catch {
      if (mine === seq) results.value = []
    } finally {
      if (mine === seq) loading.value = false
    }
  }

  watch([query, params], () => {
    clearTimeout(timer)
    timer = setTimeout(run, delay)
  })

  return { query, results, loading, params, run }
}
