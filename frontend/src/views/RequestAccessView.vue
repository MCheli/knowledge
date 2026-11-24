<script setup>
import { ref } from 'vue'
import { useAuthStore } from '@/stores/auth'
import * as authApi from '@/api/auth'
import PageHeader from '@/components/PageHeader.vue'

const auth = useAuthStore()
const message = ref('')
const sent = ref(false)
const error = ref('')

async function submit() {
  error.value = ''
  try {
    await authApi.requestEditAccess(message.value.trim())
    sent.value = true
  } catch (e) {
    error.value = e?.response?.data?.detail || 'Could not send the request.'
  }
}
</script>

<template>
  <div class="page">
    <PageHeader
      title="Request edit access"
      :subtitle="`Signed in as ${auth.user?.email} (${auth.role}).`"
    />
    <div class="card max-w-lg">
      <p class="text-sm muted">
        You can read the maps and folders the owner granted you. Ask here for more, or for edit
        access: the owner can make you an editor for a map or a folder.
      </p>
      <form v-if="!sent" class="mt-3 space-y-2" @submit.prevent="submit">
        <textarea
          v-model="message"
          class="input min-h-24"
          placeholder="What would you like to see or edit?"
        />
        <p v-if="error" class="text-sm text-red-600">{{ error }}</p>
        <button type="submit" class="btn-primary">Send request</button>
      </form>
      <p v-else class="mt-3 text-sm">Sent. The owner will see it on the Users page.</p>
    </div>
  </div>
</template>
