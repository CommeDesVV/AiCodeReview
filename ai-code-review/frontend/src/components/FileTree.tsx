import { useState } from 'react'

interface FileNode {
  name: string
  path: string
  type: 'file' | 'dir'
  children?: FileNode[]
  findingCount: number
}

interface Props {
  files: string[]
  findingCounts: Record<string, number>
  selectedFile: string
  onSelect: (path: string) => void
}

function buildTree(files: string[], findingCounts: Record<string, number>): FileNode[] {
  const root: Record<string, any> = {}
  for (const filePath of files) {
    const parts = filePath.split('/')
    let current = root
    for (let i = 0; i < parts.length; i++) {
      const isFile = i === parts.length - 1
      if (!current[parts[i]]) {
        current[parts[i]] = { type: isFile ? 'file' : 'dir', children: {}, count: 0 }
      }
      if (isFile) {
        current[parts[i]].count = findingCounts[filePath] || 0
      }
      current = current[parts[i]].children
    }
  }

  function toNodes(obj: Record<string, any>, prefix: string): FileNode[] {
    return Object.entries(obj).sort(([a], [b]) => {
      const aIsDir = obj[a].type === 'dir'
      const bIsDir = obj[b].type === 'dir'
      if (aIsDir !== bIsDir) return aIsDir ? -1 : 1
      return a.localeCompare(b)
    }).map(([name, val]) => {
      const path = prefix ? `${prefix}/${name}` : name
      if (val.type === 'dir') {
        const children = toNodes(val.children, path)
        const findingCount = children.reduce((s: number, c: FileNode) => s + c.findingCount, 0)
        return { name, path, type: 'dir' as const, children, findingCount }
      }
      return { name, path, type: 'file' as const, findingCount: val.count || 0 }
    })
  }

  return toNodes(root, '')
}

function TreeNode({ node, selectedFile, onSelect, depth }: {
  node: FileNode
  selectedFile: string
  onSelect: (path: string) => void
  depth: number
}) {
  const [expanded, setExpanded] = useState(true)
  const isSelected = node.type === 'file' && selectedFile === node.path

  if (node.type === 'dir') {
    return (
      <div>
        <div
          className="tree-dir"
          style={{ paddingLeft: depth * 16 }}
          onClick={() => setExpanded(!expanded)}
        >
          <span className="tree-arrow">{expanded ? '▾' : '▸'}</span>
          <span className="tree-dir-name">{node.name}</span>
          {node.findingCount > 0 && <span className="tree-count">{node.findingCount}</span>}
        </div>
        {expanded && node.children?.map(child => (
          <TreeNode key={child.path} node={child} selectedFile={selectedFile} onSelect={onSelect} depth={depth + 1} />
        ))}
      </div>
    )
  }

  return (
    <div
      className={`tree-file ${isSelected ? 'tree-file-selected' : ''}`}
      style={{ paddingLeft: depth * 16 + 20 }}
      onClick={() => onSelect(node.path)}
    >
      <span className="tree-file-name">{node.name}</span>
      {node.findingCount > 0 && <span className="tree-count">{node.findingCount}</span>}
    </div>
  )
}

export default function FileTree({ files, findingCounts, selectedFile, onSelect }: Props) {
  const tree = buildTree(files, findingCounts)
  const totalFindings = Object.values(findingCounts).reduce((s, c) => s + c, 0)

  return (
    <div className="file-tree">
      <div
        className={`tree-file ${!selectedFile ? 'tree-file-selected' : ''}`}
        style={{ paddingLeft: 8 }}
        onClick={() => onSelect('')}
      >
        <span className="tree-file-name">所有文件</span>
        <span className="tree-count">{totalFindings || files.length}</span>
      </div>
      {tree.map(node => (
        <TreeNode key={node.path} node={node} selectedFile={selectedFile} onSelect={onSelect} depth={0} />
      ))}
    </div>
  )
}
