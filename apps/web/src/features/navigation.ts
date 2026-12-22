import type { TFunction } from 'i18next'
import {
  BookOpen,
  Building2,
  ChartLine,
  FileSpreadsheet,
  FileText,
  GraduationCap,
  House,
  Languages,
  LayoutGrid,
  Library,
  MessagesSquare,
  ScrollText,
  SlidersHorizontal,
  Sparkles,
  Ticket,
  Users,
} from 'lucide-react'
import type { NavItem } from '@/components/layout/app-shell'
import type { Me } from '@/features/auth/session'
import { can } from '@/features/school/shared'

/** Navigation of each staff space. The content pages (/content) reuse the author's own. */
export function teacherNav(me: Me, t: TFunction): NavItem[] {
  return [
    { label: t('nav.teacher.home'), icon: House, to: '/teach' },
    { label: t('nav.teacher.students'), icon: Users, to: '/teach/students' },
    { label: t('nav.teacher.courses'), icon: BookOpen, to: '/content/courses' },
    { label: t('nav.content.documents'), icon: FileText, to: '/content/documents' },
    // Every teacher invites to the classes they open (DEC-084); `students.invite` widens it.
    { label: t('nav.teacher.invitations'), icon: Ticket, to: '/teach/invitations' },
    // Delegated permissions (§11, §23): absent = entry hidden, the action is not theirs.
    ...(can(me, 'students.import_csv') ? [{ label: t('nav.teacher.imports'), icon: FileSpreadsheet, to: '/teach/imports' }] : []),
    { label: t('nav.teacher.tracking'), icon: ChartLine, to: '/teach/follow' },
  ]
}

export function schoolNav(t: TFunction): NavItem[] {
  return [
    { label: t('nav.school.home'), icon: House, to: '/school' },
    { label: t('nav.school.students'), icon: Users, to: '/school/students' },
    { label: t('nav.school.classes'), icon: LayoutGrid, to: '/school/classes' },
    { label: t('nav.school.teachers'), icon: GraduationCap, to: '/school/teachers' },
    { label: t('nav.school.follow'), icon: ChartLine, to: '/school/follow' },
    { label: t('nav.school.courses'), icon: BookOpen, to: '/content/courses' },
    { label: t('nav.content.documents'), icon: FileText, to: '/content/documents' },
    { label: t('nav.school.invitations'), icon: Ticket, to: '/school/invitations' },
    { label: t('nav.school.imports'), icon: FileSpreadsheet, to: '/school/imports' },
    { label: t('nav.school.settings'), icon: Building2, to: '/school/settings' },
  ]
}

export function platformNav(t: TFunction): NavItem[] {
  return [
    { label: t('nav.platform.home'), icon: House, to: '/platform' },
    { label: t('nav.platform.schools'), icon: Building2, to: '/platform/schools' },
    { label: t('nav.platform.library'), icon: Library, to: '/content/courses' },
    { label: t('nav.content.documents'), icon: FileText, to: '/content/documents' },
    { label: t('nav.platform.settings'), icon: SlidersHorizontal, to: '/platform/settings' },
    { label: t('nav.platform.languages'), icon: Languages, to: '/platform/languages' },
    { label: t('nav.platform.situations'), icon: MessagesSquare, to: '/platform/situations' },
    { label: t('nav.platform.ai'), icon: Sparkles, to: '/platform/ai' },
    { label: t('nav.platform.audit'), icon: ScrollText, to: '/platform/audit' },
  ]
}

export function authorNav(me: Me, t: TFunction): NavItem[] {
  if (me.role === 'super_admin') return platformNav(t)
  if (me.role === 'school_admin') return schoolNav(t)
  return teacherNav(me, t)
}
