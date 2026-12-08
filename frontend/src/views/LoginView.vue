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

async function enterDemo() {
  if (submitting.value) return
  error.value = ''
  submitting.value = true
  try {
    await auth.demoLogin()
    router.replace(safeNext(route.query.next))
  } catch (e) {
    error.value = e.response?.data?.detail || 'The demo could not be opened. Try again in a minute.'
  } finally {
    submitting.value = false
  }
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
          <p class="text-sm muted">
            {{ auth.isDemo ? 'A notes vault, live demo' : "Mark's notes vault" }}
          </p>
        </div>
      </div>

      <p
        v-if="signInError || error"
        class="mb-4 rounded-lg bg-red-50 p-3 text-sm text-red-700 dark:bg-red-950/40 dark:text-red-300"
      >
        {{ signInError || error }}
      </p>

      <!-- The public demo deployment -->
      <template v-if="auth.isDemo">
        <span
          class="inline-flex items-center rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-medium text-amber-800 dark:bg-amber-900/40 dark:text-amber-200"
          >Live demo</span
        >
        <h2 class="mt-3 text-lg font-semibold">Look around Knowledge</h2>
        <p class="mt-2 text-sm leading-relaxed muted">
          You'll see the notes of <strong>Claudius Banks</strong>, a made-up software engineer (the
          same person as in the Tallied and Tasks demos): people, places, projects and a daily
          diary, all linked. Browse, search, follow links and edit anything. Every note is generated
          and the whole vault is rebuilt each night.
        </p>
        <button
          class="btn-primary mt-5 w-full"
          type="button"
          data-testid="enter-demo"
          :disabled="submitting"
          @click="enterDemo"
        >
          {{ submitting ? 'Opening…' : 'Enter the demo →' }}
        </button>
        <p class="mt-3 text-xs muted">No sign-up, no email, nothing to install.</p>
      </template>

      <button
        v-else-if="auth.config?.google_configured"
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

      <a
        v-if="!auth.isDemo && auth.config?.demo_url"
        :href="auth.config.demo_url"
        data-testid="demo-link"
        class="mt-6 block rounded-xl border border-paper-200 p-4 hover:border-accent-500 dark:border-ink-600"
      >
        <span class="text-sm font-semibold">Just looking? Try the live demo →</span>
        <span class="mt-1 block text-xs muted">
          Every page, filled with the made-up notes of Claudius Banks. Edit anything; no sign-in.
        </span>
      </a>
    </div>
  </div>
</template>
