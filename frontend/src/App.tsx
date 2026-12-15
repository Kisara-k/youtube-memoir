import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Link, Navigate, Route, Routes } from 'react-router'
import { Shell } from './components/layout'
import { Toasts } from './ui-kit/Toasts'
import { Tooltips } from './ui-kit/Tooltips'
import { Empty } from './components/ui'
import { DownloadsPage } from './pages/Downloads'
import { ChannelDetail, Channels } from './pages/Channels'
import { Comments } from './pages/Comments'
import { Imports } from './pages/Imports'
import { PlaylistDetail, Playlists } from './pages/Playlists'
import { Saved } from './pages/Saved'
import { Subscriptions } from './pages/Subscriptions'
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
        <Toasts />
        <Routes>
          <Route element={<Shell />}>
            <Route index element={<Overview />} />
            <Route path="videos" element={<Videos />} />
            <Route path="videos/:videoId" element={<VideoDetail />} />
            <Route path="channels" element={<Channels />} />
            <Route path="channels/:channelId" element={<ChannelDetail />} />
            <Route path="searches" element={<Searches />} />
            <Route path="playlists" element={<Playlists />} />
            <Route path="playlists/:playlistId" element={<PlaylistDetail />} />
            <Route path="subscriptions" element={<Subscriptions />} />
            <Route path="comments" element={<Comments />} />
            <Route path="saved" element={<Saved />} />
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
