import ReactMarkdown from 'react-markdown'
import remarkBreaks from 'remark-breaks'

export function AssistantMarkdown({ content }: { content: string }) {
  return (
    <div className="assistant-markdown">
      <ReactMarkdown remarkPlugins={[remarkBreaks]}>{content}</ReactMarkdown>
    </div>
  )
}
