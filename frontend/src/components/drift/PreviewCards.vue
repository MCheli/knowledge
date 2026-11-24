<script setup>
import { typeColor, typeLabel } from '@/lib/noteTypes'

defineProps({
  nodes: { type: Array, default: () => [] },
  /** Privacy mode: titles only, never the preview text. */
  titlesOnly: { type: Boolean, default: false },
  large: { type: Boolean, default: false },
})
</script>

<template>
  <TransitionGroup
    name="preview"
    tag="div"
    class="pointer-events-none flex flex-col gap-3"
    :class="large ? 'w-[26rem] max-w-[36vw]' : 'w-72 max-w-[80vw]'"
  >
    <article
      v-for="n in nodes"
      :key="n.id"
      class="drift-panel rounded-2xl px-4 py-3"
      :class="large ? 'text-base' : 'text-sm'"
    >
      <div class="mb-1 flex items-center gap-2 text-[11px] uppercase tracking-wider text-white/55">
        <span
          class="inline-block h-2 w-2 rounded-full"
          :style="{ backgroundColor: typeColor(n.type) }"
        />
        {{ typeLabel(n.type) }}
      </div>
      <h3 class="font-semibold leading-snug text-white" :class="large ? 'text-xl' : ''">
        {{ n.title }}
      </h3>
      <p
        v-if="!titlesOnly && n.summary_short"
        class="mt-1 leading-relaxed text-white/75"
        :class="large ? 'text-[15px]' : 'text-[13px]'"
      >
        {{ n.summary_short }}
      </p>
    </article>
  </TransitionGroup>
</template>

<style scoped>
.preview-enter-active,
.preview-leave-active,
.preview-move {
  transition:
    opacity 1.4s ease,
    transform 1.4s ease;
}
.preview-enter-from {
  opacity: 0;
  transform: translateY(10px) scale(0.98);
}
.preview-leave-to {
  opacity: 0;
  transform: translateY(-6px) scale(0.98);
}
.preview-leave-active {
  position: absolute;
}
</style>
