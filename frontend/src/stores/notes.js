import { defineStore } from 'pinia'
import * as notesApi from '@/api/notes'

/** Small cache of note payloads for hover previews and back navigation. */
export const useNotesStore = defineStore('notes', {
  state: () => ({
    cache: {},
    pending: {},
  }),
  actions: {
    async fetch(path, { force = false } = {}) {
      if (!force && this.cache[path]) return this.cache[path]
      if (this.pending[path]) return this.pending[path]
      const p = notesApi
        .getNote(path)
        .then(({ data }) => {
          this.cache[path] = data
          return data
        })
        .finally(() => {
          delete this.pending[path]
        })
      this.pending[path] = p
      return p
    },
    invalidate() {
      this.cache = {}
    },
  },
})
