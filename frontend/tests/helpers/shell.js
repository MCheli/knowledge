import { defineComponent, h } from 'vue'
import AppShell from '@/components/AppShell.vue'
import PhoneTabBar from '@/components/PhoneTabBar.vue'

/** The navigation as App.vue renders it: the shell around the page, and the phone tab bar. */
export const Shell = defineComponent({
  setup(_props, { slots }) {
    return () => [h(AppShell, null, { default: () => slots.default?.() }), h(PhoneTabBar)]
  },
})
