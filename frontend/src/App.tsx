import { Component, Suspense, lazy, type ReactNode } from 'react';
import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import Layout from './components/Layout';
import { NotFoundPage } from './components/ui';
import { useAuth } from './context/AuthContext';
import { ForgotPasswordPage, LoginPage, RegisterPage, ResetPasswordPage, VerifyEmailPage } from './pages/AuthPages';
import DashboardPage, { AnnouncementsPage } from './pages/DashboardPage';
import ProfilePage from './pages/ProfilePage';
import SettingsPage from './pages/SettingsPage';
// Route-level code splitting: heavy pages (charts, editors) load on demand.
const ResumePage = lazy(() => import('./pages/ResumePage'));
const SkillGapPage = lazy(() =>
  import('./pages/SkillsPage').then((m) => ({ default: m.SkillGapPage })));
const MySkillsPage = lazy(() =>
  import('./pages/SkillsPage').then((m) => ({ default: m.MySkillsPage })));
const CareersPage = lazy(() =>
  import('./pages/SkillsPage').then((m) => ({ default: m.CareersPage })));
const AssessmentsPage = lazy(() => import('./pages/AssessmentsPage'));
const RoadmapPage = lazy(() =>
  import('./pages/LearningPages').then((m) => ({ default: m.RoadmapPage })));
const InterviewsPage = lazy(() =>
  import('./pages/LearningPages').then((m) => ({ default: m.InterviewsPage })));
const ProjectsPage = lazy(() =>
  import('./pages/LearningPages').then((m) => ({ default: m.ProjectsPage })));
const AssistantPage = lazy(() => import('./pages/AssistantPage'));
const AnalyticsPage = lazy(() =>
  import('./pages/AnalyticsPages').then((m) => ({ default: m.AnalyticsPage })));
const AdminPage = lazy(() =>
  import('./pages/AnalyticsPages').then((m) => ({ default: m.AdminPage })));
import { AffiliationsPage, InstitutionsPage, StudentDetailPage, StudentsPage } from './pages/StaffPages';
import { CollegeDetailPage, CollegesPage, CollabProjectDetailPage, CollabProjectsPage, CommunitiesPage, CommunityDetailPage, PostDetailPage, AccountabilityPage, ConversationPage, EventDetailPage, EventsPage, MessagesPage, StudyGroupDetailPage, StudyGroupsPage, ConnectionsPage, DiscoverPage, NotificationsPage, PublicProfilePage, BookmarksPage } from './pages/EcosystemPages';
import type { Role } from './types';

class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    if (this.state.failed) {
      return (
        <div className="mx-auto max-w-md p-10 text-center">
          <h1 className="text-xl font-bold">Something went wrong</h1>
          <p className="mt-2 text-sm text-slate-500">Please refresh the page. If it keeps happening, contact support.</p>
          <button className="btn-primary mt-5" onClick={() => window.location.reload()}>Refresh</button>
        </div>
      );
    }
    return this.props.children;
  }
}

function Protected({ children, roles }: { children: ReactNode; roles?: Role[] }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <p className="p-10 text-center text-slate-500">Loading SkillBridge AI…</p>;
  if (!user) return <Navigate to="/login" replace />;
  // Temporary-password accounts may only reach Settings (change password)
  // until they set their own password; the API enforces the same rule.
  if (user.must_change_password && location.pathname !== '/settings') {
    return <Navigate to="/settings" replace />;
  }
  if (roles && !roles.includes(user.role)) return <Navigate to="/" replace />;
  return <>{children}</>;
}

const STAFF: Role[] = ['placement_officer', 'college_admin', 'platform_admin'];

export default function App() {
  const location = useLocation();
  return (
    // Keyed by route: a crash on one page must not stick across SPA navigation.
    <ErrorBoundary key={location.pathname}>
    <Suspense fallback={<p className="p-10 text-center text-slate-500">Loading…</p>}>
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />
      <Route path="/verify-email" element={<VerifyEmailPage />} />
      <Route element={<Protected><Layout /></Protected>}>
        <Route index element={<DashboardPage />} />
        <Route path="profile" element={<Protected roles={['student']}><ProfilePage /></Protected>} />
        <Route path="students" element={<Protected roles={STAFF}><StudentsPage /></Protected>} />
        <Route path="students/:userId" element={<Protected roles={STAFF}><StudentDetailPage /></Protected>} />
        <Route path="institutions" element={<Protected roles={STAFF}><InstitutionsPage /></Protected>} />
        <Route path="affiliations" element={<Protected roles={STAFF}><AffiliationsPage /></Protected>} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="colleges" element={<Protected roles={['student']}><CollegesPage /></Protected>} />
        <Route path="discover" element={<Protected roles={['student']}><DiscoverPage /></Protected>} />
        <Route path="students/:userId/public" element={<Protected roles={['student']}><PublicProfilePage /></Protected>} />
        <Route path="connections" element={<Protected roles={['student']}><ConnectionsPage /></Protected>} />
        <Route path="notifications" element={<NotificationsPage />} />
        <Route path="announcements" element={<AnnouncementsPage />} />
        <Route path="collab-projects" element={<Protected roles={['student']}><CollabProjectsPage /></Protected>} />
        <Route path="collab-projects/:projectId" element={<Protected roles={['student']}><CollabProjectDetailPage /></Protected>} />
        <Route path="communities" element={<Protected roles={['student']}><CommunitiesPage /></Protected>} />
        <Route path="bookmarks" element={<Protected roles={['student']}><BookmarksPage /></Protected>} />
        <Route path="communities/:communityId" element={<Protected roles={['student']}><CommunityDetailPage /></Protected>} />
        <Route path="posts/:postId" element={<Protected roles={['student']}><PostDetailPage /></Protected>} />
        <Route path="study-groups" element={<Protected roles={['student']}><StudyGroupsPage /></Protected>} />
        <Route path="study-groups/:groupId" element={<Protected roles={['student']}><StudyGroupDetailPage /></Protected>} />
        <Route path="events" element={<Protected roles={['student']}><EventsPage /></Protected>} />
        <Route path="events/:eventId" element={<Protected roles={['student']}><EventDetailPage /></Protected>} />
        <Route path="messages" element={<Protected roles={['student']}><MessagesPage /></Protected>} />
        <Route path="messages/:userId" element={<Protected roles={['student']}><ConversationPage /></Protected>} />
        <Route path="accountability" element={<Protected roles={['student']}><AccountabilityPage /></Protected>} />
        <Route path="colleges/:collegeId" element={<Protected roles={['student']}><CollegeDetailPage /></Protected>} />
        <Route path="resume" element={<Protected roles={['student']}><ResumePage /></Protected>} />
        <Route path="skills" element={<Protected roles={['student']}><MySkillsPage /></Protected>} />
        <Route path="careers" element={<Protected roles={['student']}><CareersPage /></Protected>} />
        <Route path="skill-gap" element={<Protected roles={['student']}><SkillGapPage /></Protected>} />
        <Route path="assessments" element={<Protected roles={['student']}><AssessmentsPage /></Protected>} />
        <Route path="roadmap" element={<Protected roles={['student']}><RoadmapPage /></Protected>} />
        <Route path="interviews" element={<Protected roles={['student']}><InterviewsPage /></Protected>} />
        <Route path="projects" element={<Protected roles={['student']}><ProjectsPage /></Protected>} />
        <Route path="assistant" element={<Protected roles={['student']}><AssistantPage /></Protected>} />
        <Route path="analytics" element={<Protected roles={STAFF}><AnalyticsPage /></Protected>} />
        <Route path="admin" element={<Protected roles={['platform_admin']}><AdminPage /></Protected>} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
      <Route path="*" element={<NotFoundPage homeTo="/login" homeLabel="Go to sign in" />} />
    </Routes>
    </Suspense>
    </ErrorBoundary>
  );
}
