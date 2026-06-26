import { useMemo, useState } from 'react'

interface TreeNode {
  name: string
  path: string
  type: 'file' | 'directory'
  children: TreeNode[]
}

interface Props {
  files: string[]
  selected: Set<string>
  onToggle: (path: string) => void
  onToggleDir: (dirPath: string, filePaths: string[], checked: boolean) => void
}

function buildTree(files: string[]): TreeNode[] {
  const root: Record<string, any> = {}
  for (const fp of files) {
    const parts = fp.split('/')
    let cur = root
    for (let i = 0; i < parts.length; i++) {
      const isFile = i === parts.length - 1
      if (!cur[parts[i]]) cur[parts[i]] = { children: {} }
      if (isFile) cur[parts[i]]._isFile = true
      cur = cur[parts[i]].children
    }
  }

  function toNodes(obj: Record<string, any>, prefix: string): TreeNode[] {
    return Object.entries(obj)
      .sort(([a], [b]) => {
        const aIsDir = !obj[a]._isFile
        const bIsDir = !obj[b]._isFile
        if (aIsDir !== bIsDir) return aIsDir ? -1 : 1
        return a.localeCompare(b)
      })
      .map(([name, val]) => {
        const path = prefix ? `${prefix}/${name}` : name
        if (!val._isFile) {
          const children = toNodes(val.children, path)
          return { name, path, type: 'directory' as const, children }
        }
        return { name, path, type: 'file' as const, children: [] }
      })
  }
  return toNodes(root, '')
}

/** Get all descendant file paths under a tree node. */
function collectFiles(node: TreeNode): string[] {
  if (node.type === 'file') return [node.path]
  return node.children.flatMap(collectFiles)
}

function getState(node: TreeNode, selected: Set<string>): 'checked' | 'unchecked' | 'mixed' {
  if (node.type === 'file') return selected.has(node.path) ? 'checked' : 'unchecked'
  let checked = 0, total = 0
  for (const c of node.children) {
    const s = getState(c, selected)
    if (s === 'checked') checked++
    else if (s === 'mixed') return 'mixed'
    total++
  }
  if (checked === total) return 'checked'
  if (checked === 0) return 'unchecked'
  return 'mixed'
}

function TreeNodeItem({ node, selected, onToggle, onToggleDir, depth }: {
  node: TreeNode
  selected: Set<string>
  onToggle: (path: string) => void
  onToggleDir: (dirPath: string, filePaths: string[], checked: boolean) => void
  depth: number
}) {
  const [expanded, setExpanded] = useState(true)
  const state = getState(node, selected)

  if (node.type === 'directory') {
    return (
      <div>
        <div className="tree-dir" style={{ paddingLeft: depth * 16 }} onClick={() => setExpanded(!expanded)}>
          <span className="tree-arrow">{expanded ? '▾' : '▸'}</span>
          <input type="checkbox"
            ref={el => { if (el) el.indeterminate = state === 'mixed' }}
            checked={state === 'checked'}
            onChange={() => onToggleDir(node.path, collectFiles(node), state !== 'checked')}
            onClick={e => e.stopPropagation()}
          />
          <span className="tree-dir-name">{node.name}</span>
        </div>
        {expanded && node.children.map(child => (
          <TreeNodeItem key={child.path} node={child} selected={selected}
            onToggle={onToggle} onToggleDir={onToggleDir} depth={depth + 1} />
        ))}
      </div>
    )
  }

  return (
    <div className="tree-file" style={{ paddingLeft: depth * 16 + 20 }} onClick={() => onToggle(node.path)}>
      <input type="checkbox" checked={state === 'checked'} readOnly />
      <span className="tree-file-name">{node.name}</span>
    </div>
  )
}

export default function CheckboxTree({ files, selected, onToggle, onToggleDir }: Props) {
  const tree = useMemo(() => buildTree(files), [files])

  return (
    <div className="file-tree">
      {tree.map(node => (
        <TreeNodeItem key={node.path} node={node} selected={selected}
          onToggle={onToggle} onToggleDir={onToggleDir} depth={0} />
      ))}
    </div>
  )
}
