// 画面に描いた SVG を画像にする (設計図を審査に出す・手描きの下書きにするため)。
import i18n from './i18n.js'

// SVG を指定の幅の canvas に描く
export async function svgToCanvas(svgEl, width = 1600) {
  const vb = svgEl.viewBox.baseVal
  const height = Math.round((width * vb.height) / vb.width)
  const clone = svgEl.cloneNode(true)
  clone.setAttribute('width', width)
  clone.setAttribute('height', height)
  clone.removeAttribute('class')
  const xml = new XMLSerializer().serializeToString(clone)
  const url = URL.createObjectURL(new Blob([xml], { type: 'image/svg+xml;charset=utf-8' }))
  try {
    const img = new Image()
    img.decoding = 'async'
    img.src = url
    await img.decode()
    const canvas = document.createElement('canvas')
    canvas.width = width
    canvas.height = height
    canvas.getContext('2d').drawImage(img, 0, 0, width, height)
    return canvas
  } finally {
    URL.revokeObjectURL(url)
  }
}

export function canvasToPngFile(canvas, filename) {
  return new Promise((resolve, reject) =>
    canvas.toBlob((b) => (b
      ? resolve(new File([b], filename, { type: 'image/png' }))
      : reject(new Error(i18n.global.t('api.imageError')))), 'image/png'))
}

export async function svgToPngFile(svgEl, filename, width = 1600) {
  return canvasToPngFile(await svgToCanvas(svgEl, width), filename)
}
