<script setup>
import { computed, ref } from 'vue'
import { diffLines, diffStats } from '@/lib/diff'

const props = defineProps({
  /** The note as it is in the vault now. */
  theirs: { type: String, required: true },
  /** The note as it is in the editor. */
  mine: { type: String, required: true },
  /** Front matter on both sides, shown when they differ. */
  theirsFrontMatter: { type: Object, default: null },
  mineFrontMatter: { type: Object, default: null },
})
const emit = defineEmits(['resolve', 'cancel'])

const ops = computed(() => diffLines(props.theirs, props.mine))
const stats = computed(() => diffStats(ops.value))
const manual = ref(false)
const merged = ref('')
const frontMatterSide = ref('mine')
const frontMatterDiffers = computed(
  () =>
    props.theirsFrontMatter &&
    props.mineFrontMatter &&
    JSON.stringify(props.theirsFrontMatter) !== JSON.stringify(props.mineFrontMatter)
)

function pick(side) {
  const body = side === 'theirs' ? props.theirs : props.mine
  emit('resolve', { body, frontMatter: chosenFrontMatter(side) })
}
function startManual() {
  merged.value = props.mine
  manual.value = true
}
function finishManual() {
  emit('resolve', { body: merged.value, frontMatter: chosenFrontMatter(frontMatterSide.value) })
}
function chosenFrontMatter(side) {
  if (!frontMatterDiffers.value) return props.mineFrontMatter || props.theirsFrontMatter
  return side === 'theirs' ? props.theirsFrontMatter : props.mineFrontMatter
}
</script>

<template>
  <div class="space-y-3" data-merge-view>
    <div
      class="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950/40 dark:text-amber-200"
    >
      <p class="font-medium">This note changed while you were editing it.</p>
      <p class="mt-1">
        Someone else (another editor, an AI session) saved a different version.
        <span data-merge-stats>
          {{ stats.added }} line{{ stats.added === 1 ? '' : 's' }} only in yours,
          {{ stats.removed }} only in theirs.
        </span>
        Keep one side, or merge by hand.
      </p>
    </div>

    <div v-if="frontMatterDiffers" class="card text-sm">
      <p class="mb-2 font-medium">Properties differ too. Use:</p>
      <label class="mr-4 inline-flex items-center gap-1">
        <input v-model="frontMatterSide" type="radio" value="theirs" /> theirs
      </label>
      <label class="inline-flex items-center gap-1">
        <input v-model="frontMatterSide" type="radio" value="mine" /> mine
      </label>
    </div>

    <div v-if="!manual" class="card overflow-x-auto p-0">
      <pre
        class="m-0 p-3 font-mono text-xs leading-5"
      ><template v-for="(op, i) in ops" :key="i"><span
          :class="{
            'block bg-red-100 text-red-900 dark:bg-red-950/50 dark:text-red-200': op.kind === 'del',
            'block bg-green-100 text-green-900 dark:bg-green-950/50 dark:text-green-200':
              op.kind === 'add',
            'block muted': op.kind === 'same',
          }"
          :data-op="op.kind"
        >{{ op.kind === 'del' ? '- ' : op.kind === 'add' ? '+ ' : '  ' }}{{ op.text || ' ' }}</span></template></pre>
    </div>
    <p v-if="!manual" class="text-xs muted">
      Red lines are theirs only, green lines are yours only.
    </p>

    <div v-else class="grid gap-3 md:grid-cols-2">
      <div>
        <p class="mb-1 text-xs font-medium muted">Theirs (read-only)</p>
        <textarea
          class="input h-80 font-mono text-xs"
          :value="theirs"
          readonly
          data-merge-theirs
        ></textarea>
      </div>
      <div>
        <p class="mb-1 text-xs font-medium muted">Merged (edit, then save)</p>
        <textarea
          v-model="merged"
          class="input h-80 font-mono text-xs"
          data-merge-merged
        ></textarea>
      </div>
    </div>

    <div class="flex flex-wrap gap-2">
      <template v-if="!manual">
        <button type="button" class="btn-primary" data-action="keep-mine" @click="pick('mine')">
          Keep mine
        </button>
        <button type="button" class="btn-ghost" data-action="use-theirs" @click="pick('theirs')">
          Use theirs
        </button>
        <button type="button" class="btn-ghost" data-action="merge" @click="startManual">
          Merge by hand
        </button>
      </template>
      <template v-else>
        <button type="button" class="btn-primary" data-action="save-merged" @click="finishManual">
          Save merged
        </button>
        <button type="button" class="btn-ghost" @click="manual = false">Back</button>
      </template>
      <button type="button" class="btn-ghost ml-auto" data-action="cancel" @click="emit('cancel')">
        Cancel
      </button>
    </div>
  </div>
</template>
