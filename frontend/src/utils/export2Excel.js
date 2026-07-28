import * as XLSX from 'xlsx'

export function exportJson2Excel({
  jsonList,
  multiHeader = [],
  header,
  filename,
  merges = [],
  autoWidth = true,
  bookType = 'xlsx'
} = {}) {
  filename = filename || 'excel-list'
  filename += '.' + bookType

  const wb = XLSX.utils.book_new()
  const ws = data2ws(jsonList, {
    header,
    multiHeader
  })

  if (merges.length > 0) {
    if (!ws['!merges']) ws['!merges'] = []
    ws['!merges'].push(...merges)
  }

  if (autoWidth) {
    const colWidth = autoWidth(ws)
    ws['!cols'] = colWidth
  }

  XLSX.utils.book_append_sheet(wb, ws, filename)
  XLSX.writeFile(wb, filename)
}

function data2ws(data) {
  const ws = {}
  const range = {
    s: {
      c: 10000000,
      r: 10000000
    },
    e: {
      c: 0,
      r: 0
    }
  }

  for (let R = 0; R != data.length; ++R) {
    for (let C = 0; C != data[R].length; ++C) {
      if (range.s.r > R) range.s.r = R
      if (range.s.c > C) range.s.c = C
      if (range.e.r < R) range.e.r = R
      if (range.e.c < C) range.e.c = C
      const cell = {
        v: data[R][C]
      }
      if (cell.v === null) continue
      const cellRef = XLSX.utils.encode_cell({
        c: C,
        r: R
      })
      if (typeof cell.v === 'number') cell.t = 'n'
      else if (typeof cell.v === 'boolean') cell.t = 'b'
      else if (cell.v instanceof Date) {
        cell.t = 'n'
        cell.z = XLSX.SSF._table[14]
        cell.v = datify(cell.v)
      } else cell.t = 's'
      ws[cellRef] = cell
    }
  }
  if (range.s.c < 10000000) {
    ws['!ref'] = XLSX.utils.encode_range(range)
  }
  return ws
}

function autoWidth(ws) {
  const colWidth = []
  if (ws['!ref']) {
    const range = XLSX.utils.decode_range(ws['!ref'])
    for (let C = range.s.c; C <= range.e.c; ++C) {
      const len = getColumnLength(C, ws)
      colWidth.push({
        wch: len
      })
    }
  }
  return colWidth
}

function getColumnLength(col, ws) {
  let maxlen = 10
  for (let R = range.s.r; R <= range.e.r; ++R) {
    const cell_ref = XLSX.utils.encode_cell({
      c: col,
      r: R
    })
    if (!ws[cell_ref]) continue
    const value = ws[cell_ref].v
    const colinf = ws[cell_ref]
    if (!colinf) continue
    let celllen = 0
    if (colinf.h) celllen = colinf.h * 5
    else {
      celllen = (value && value.toString().length) || 0
      if (colinf.t !== 's') celllen--
    }
    maxlen = Math.max(maxlen, celllen)
  }
  return maxlen + 5
}

function datify() {
  return Math.round((date.getTime() - new Date('1900-01-01')) / (1000 * 60 * 60 * 24)) + 2
}

export default exportJson2Excel
