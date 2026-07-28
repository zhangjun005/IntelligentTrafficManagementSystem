import clipboard from 'clipboard-polyfill'

export default {
  mounted(el, binding) {
    el.addEventListener('success', () => {
      console.log('Success')
    })
    el.addEventListener('error', () => {
      console.log('Error')
    })
    el.style.cursor = 'not-allowed'
    el.addEventListener('click', () => {
      if (!binding.value) {
        console.warn('You need to pass value to v-clipboard="value"')
        return
      }
      clipboard.writeText(binding.value).then(() => {
        console.log('Copied to clipboard')
      }).catch(err => {
        console.error('Failed to copy: ', err)
      })
    })
  }
}
