import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Link, Navigate, Route, Routes } from 'react-router'
import { Shell } from './components/layout'
import { Tooltips } from './components/Tooltips'
import { Empty } from './components/ui'
import { DownloadsPage } from './pages/Downloads'
import { ChannelDetail, Channels } from './pages/Channels'
import { Imports } from './pages/Imports'
import { Overview } from './pages/Overview'
import { Review } from './pages/Review'
import { Searches } from './pages/Searches'
import { SettingsPage } from './pages/SettingsPage'
import { VideoDetail } from './pages/VideoDetail'
import { Videos } from './pages/Videos'

const client = new QueryClient({ defaultOptions: { queries: { staleTime: 30_000, refetchOnWindowFocus: false, retry: 1 } } })

export default function App() {
  return (
    <QueryClientProvider client={client}>
      <BrowserRouter>
        <Tooltips />
        <Routes>
          <Route element={<Shell />}>
            <Route index element={<Overview />} />
            <Route path="videos" element={<Videos />} />
            <Route path="videos/:videoId" element={<VideoDetail />} />
            <Route path="channels" element={<Channels />} />
            <Route path="channels/:channelId" element={<ChannelDetail />} />
            <Route path="searches" element={<Searches />} />
            <Route path="imports" element={<Imports />} />
            <Route path="review" element={<Review />} />
            <Route path="downloads" element={<DownloadsPage />} />
            <Route path="archive" element={<Navigate to="/downloads?kind=images" replace />} />
            <Route path="settings" element={<SettingsPage />} />
            <Route path="*" element={<div className="page"><div className="card"><Empty title="Page not found"><Link className="btn" to="/">Back to the overview</Link></Empty></div></div>} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  )
}
