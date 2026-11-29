// 画面に描いた SVG を PNG の File にする (設計図を審査に出すため)。
export async function svgToPngFile(svgEl, filename, width = 1600) {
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
    const blob = await new Promise((resolve, reject) =>
      canvas.toBlob((b) => (b ? resolve(b) : reject(new Error('設計図を画像にできませんでした。'))), 'image/png'))
    return new File([blob], filename, { type: 'image/png' })
  } finally {
    URL.revokeObjectURL(url)
  }
}
