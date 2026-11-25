<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { googleLoginUrl, safeNext } from '@/lib/login'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()

const email = ref('')
const submitting = ref(false)
const error = ref('')

const errorMessages = {
  google: 'Google sign-in did not complete. Try again.',
  unverified: 'That Google account has no verified email address.',
  'not-allowed': 'That account is not on the allowlist. Ask the owner for access.',
}
const signInError = computed(() => errorMessages[route.query.error] || '')

onMounted(async () => {
  if (!auth.initialized) await auth.init()
  if (auth.user) {
    router.replace(safeNext(route.query.next))
    return
  }
  await auth.loadConfig()
})

function googleLogin() {
  window.location.href = googleLoginUrl(route.query.next)
}

async function devLogin() {
  if (submitting.value) return
  error.value = ''
  submitting.value = true
  try {
    await auth.devLogin(email.value.trim())
    router.replace(safeNext(route.query.next))
  } catch (e) {
    error.value = e.response?.data?.detail || 'Sign-in failed.'
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="flex min-h-dvh items-center justify-center px-4">
    <div class="card w-full max-w-sm">
      <div class="mb-6 flex items-center gap-3">
        <img src="/favicon.svg" alt="" class="h-10 w-10 rounded-xl" />
        <div>
          <h1 class="text-xl font-semibold tracking-tight">Knowledge</h1>
          <p class="text-sm muted">Mark's notes vault</p>
        </div>
      </div>

      <p
        v-if="signInError || error"
        class="mb-4 rounded-lg bg-red-50 p-3 text-sm text-red-700 dark:bg-red-950/40 dark:text-red-300"
      >
        {{ signInError || error }}
      </p>

      <button
        v-if="auth.config?.google_configured"
        class="btn-primary w-full"
        type="button"
        @click="googleLogin"
      >
        Sign in with Google
      </button>
      <p v-else-if="auth.config && !auth.config.dev_login" class="text-sm muted">
        Google sign-in is not configured on this deployment.
      </p>

      <form v-if="auth.config?.dev_login" class="mt-4 space-y-2" @submit.prevent="devLogin">
        <p class="text-xs muted">Development login (KNOWLEDGE_DEV_LOGIN=1)</p>
        <input
          v-model="email"
          class="input"
          type="email"
          placeholder="you@example.com"
          autocomplete="email"
          autocapitalize="off"
          autocorrect="off"
          enterkeyhint="go"
          required
        />
        <button
          class="btn-ghost w-full border border-paper-300 dark:border-ink-600"
          type="submit"
          :disabled="submitting"
        >
          Sign in as this email
        </button>
      </form>
    </div>
  </div>
</template>
