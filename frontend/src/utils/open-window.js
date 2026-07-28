export default function openWindow(url, title, w, h) {
  const dualScreenLeft = window.screenLeft !== undefined ? window.screenLeft : screen.left
  const dualScreenTop = window.screenTop !== undefined ? window.screenTop : screen.top

  const width = window.innerWidth ? window.innerWidth : document.documentElement.clientWidth
  const height = window.innerHeight ? window.innerHeight : document.documentElement.clientHeight

  if (arguments.length === 3) {
    w = 800
    h = 600
  }

  const left = (width / 2) - (w / 2) + dualScreenLeft
  const top = (height / 2) - (h / 2) + dualScreenTop

  const windowFeatures = `toolbar=no, location=no, status=no, menubar=no, scrollbars=yes, alwaysRaised=yes, width=${w}, height=${h}, top=${top}, left=${left}`
  return window.open(url, title, windowFeatures)
}
