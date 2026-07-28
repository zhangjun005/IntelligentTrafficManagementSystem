<template>
  <div></div>
</template>

<script>
import { isMobile } from '@/utils/device'

export default {
  name: 'RootRedirect',
  created() {
    const target = isMobile() ? '/m/login' : '/login'
    this.$router.replace(target)
  }
}
</script>
