import { ref } from 'vue'

/** Tiny loader state: data / loading / error around an async fetch. */
export function useAsync(fetcher) {
  const data = ref(null)
  const loading = ref(false)
  const error = ref('')
  let seq = 0

  async function load(...args) {
    const mine = ++seq
    loading.value = true
    error.value = ''
    try {
      const result = await fetcher(...args)
      if (mine === seq) data.value = result
      return result
    } catch (e) {
      if (mine === seq) {
        data.value = null
        error.value =
          e?.response?.status === 404
            ? 'Not found, or not in your scope.'
            : e?.response?.data?.detail || 'Something went wrong.'
      }
      return null
    } finally {
      if (mine === seq) loading.value = false
    }
  }

  return { data, loading, error, load }
}
