<script setup lang="ts">
import { row, type Pair } from '../studio'
const rows = defineModel<Pair[]>({ required: true })
function append() {
  const last = rows.value.at(-1)
  if ((last?.key || last?.value) && rows.value.length < 101) rows.value.push(row())
}
function remove(i:number) {
  rows.value.splice(i,1)
  if (!rows.value.length) rows.value.push(row())
}
</script>
<template>
  <table>
    <thead>
      <tr>
        <th class="small">
          <input
            type="checkbox"
            aria-label="Toggle all"
            :checked="rows.every((r) => r.on)"
            @change="rows.forEach((r) => (r.on = ($event.target as HTMLInputElement).checked))"
          />
        </th>
        <th>Key</th>
        <th>Value</th>
        <th class="small">
          <button aria-label="Add row" @click="rows.push(row())"><i i-carbon-add /></button>
        </th>
      </tr>
    </thead>
    <tbody>
      <tr v-for="(r, i) in rows" :key="i">
        <td><input v-model="r.on" type="checkbox" :aria-label="'Enable row ' + (i + 1)" /></td>
        <td>
          <input
            v-model="r.key"
            :aria-label="'Key ' + (i + 1)"
            placeholder="Enter key…"
            @input="nextTick(append)"
          />
        </td>
        <td>
          <input
            v-model="r.value"
            :aria-label="'Value ' + (i + 1)"
            placeholder="Enter value…"
            @input="nextTick(append)"
          />
        </td>
        <td>
          <button
            aria-label="Remove row"
            @click="remove(i)"
          >
            <i i-carbon-trash-can />
          </button>
        </td>
      </tr>
    </tbody>
  </table>
</template>

