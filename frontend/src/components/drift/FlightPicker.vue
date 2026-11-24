<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { MODES, STILL, modeInfo } from '@/lib/drift/flight'

const props = defineProps({
  mode: { type: String, required: true },
  flying: { type: Boolean, default: false },
  paused: { type: Boolean, default: false },
  // Open the menu above the button (the phone's bottom bar) instead of below it.
  up: { type: Boolean, default: false },
})
const emit = defineEmits(['pick'])

const open = ref(false)
const root = ref(null)
const current = computed(() => modeInfo(props.mode) || modeInfo(STILL))
const state = computed(() => {
  if (props.mode === STILL) return 'off'
  if (props.flying) return 'on'
  return props.paused ? 'paused' : 'off'
})

function pick(id) {
  open.value = false
  emit('pick', id)
}
function onOutside(e) {
  if (open.value && root.value && !root.value.contains(e.target)) open.value = false
}
onMounted(() => document.addEventListener('pointerdown', onOutside, true))
onBeforeUnmount(() => document.removeEventListener('pointerdown', onOutside, true))
</script>

<template>
  <div ref="root" class="relative">
    <button
      type="button"
      class="drift-btn"
      :class="{ 'is-on': state === 'on' }"
      :title="current.description + (state === 'paused' ? ' (paused: resumes when idle)' : '')"
      aria-haspopup="listbox"
      :aria-expanded="open"
      data-test="flight-picker"
      @click="open = !open"
    >
      <span
        class="inline-block h-1.5 w-1.5 rounded-full"
        :class="{
          'bg-[#5eead4] animate-pulse': state === 'on',
          'bg-[#f5d90a]': state === 'paused',
          'bg-white/40': state === 'off',
        }"
      />
      Flight: {{ current.name }}
    </button>
    <Transition name="drift-fade">
      <ul
        v-if="open"
        role="listbox"
        aria-label="Flight mode"
        class="drift-panel absolute z-20 w-72 max-w-[calc(100vw-1.5rem)] rounded-2xl p-1.5 text-sm"
        :class="up ? 'bottom-full left-0 mb-2' : 'right-0 top-full mt-2'"
      >
        <li v-for="m in MODES" :key="m.id">
          <button
            type="button"
            role="option"
            :aria-selected="m.id === mode"
            class="flex w-full flex-col items-start rounded-xl px-3 py-2 text-left hover:bg-white/10"
            :class="m.id === mode ? 'bg-white/10' : ''"
            :data-mode="m.id"
            @click="pick(m.id)"
          >
            <span class="font-medium" :class="m.id === mode ? 'text-[#5eead4]' : 'text-white/90'">
              {{ m.name }}
            </span>
            <span class="text-xs text-white/50">{{ m.description }}</span>
          </button>
        </li>
      </ul>
    </Transition>
  </div>
</template>
