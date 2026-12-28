import { NgModule, provideBrowserGlobalErrorListeners } from '@angular/core';
import { BrowserModule, provideClientHydration } from '@angular/platform-browser';
import { AppRoutingModule } from './app-routing-module';
import { App } from './app';
import { HttpClientModule } from '@angular/common/http';
import { ReactiveFormsModule } from '@angular/forms';
import { RouterModule } from '@angular/router';
import { provideAnimationsAsync } from '@angular/platform-browser/animations/async';
import { MaterialModule } from './material/material-module';
import { Home } from './components/pages/home/home';
import { Login } from './components/pages/login/login';
import { Sidenav } from './components/sidenav/sidenav';
import { BrowserAnimationsModule } from '@angular/platform-browser/animations';
import { Landing } from './components/pages/landing/landing';
import { Body } from './components/layouts/body/body';
import { IncidentSla } from './components/pages/incident-sla/incident-sla';
import { MAT_DATE_LOCALE } from '@angular/material/core';
import { KpiCard } from './components/kpi-card/kpi-card';
import { BaseChartDirective, provideCharts, withDefaultRegisterables } from 'ng2-charts';
import { ProjectExplorerTable } from './components/charts/project-explorer-table/project-explorer-table';
import { ResolverPerformance } from './components/charts/SLA/resolver-performance/resolver-performance';
import { RequirementSla } from './components/pages/requirement-sla/requirement-sla';
import { RequirementSlaSolutionTrend } from './components/charts/SLA/requirement-sla-solution-trend/requirement-sla-solution-trend';
import { ProjectParticipation } from './components/charts/SLA/project-participation/project-participation';
import { HomeExecutiveSummary } from './components/charts/Home/home-executive-summary/home-executive-summary';
import { IncidentConsolidated } from './components/pages/incident-consolidated/incident-consolidated';
import { CategoryDistribution } from './components/charts/Consolidated/category-distribution/category-distribution';
import { ProjectMonthlyTop } from './components/charts/Consolidated/project-monthly-top/project-monthly-top';
import { PriorityMonthlyStack } from './components/charts/Consolidated/priority-monthly-stack/priority-monthly-stack';
import { RequirementConsolidated } from './components/pages/requirement-consolidated/requirement-consolidated';
import { CommonModule } from '@angular/common';
import { VolumeMonth } from './components/charts/volume-month/volume-month';
import { ResolverPerformanceTable } from './components/charts/Consolidated/resolver-performance-table/resolver-performance-table';
import { DescriptionMonthExplorer } from './components/charts/Consolidated/description-month-explorer/description-month-explorer';
import { TechnicalEventsTable } from './components/charts/Consolidated/technical-events-table/technical-events-table';
import { IncidentPercentageBars } from './components/charts/Consolidated/incident-percentage-bars/incident-percentage-bars';
import { TopDescriptionProject } from './components/charts/Consolidated/top-description-project/top-description-project';
import { TopTechnicalDetails } from './components/charts/Consolidated/top-technical-details/top-technical-details';
import { ResolverMonthlyTickets } from './components/charts/Consolidated/resolver-monthly-tickets/resolver-monthly-tickets';
import { RequirementSlaTypeExplorer } from './components/charts/SLA/requirement-sla-type-explorer/requirement-sla-type-explorer';
import { RequirementSlaComplianceDonut } from './components/charts/SLA/requirement-sla-compliance-donut/requirement-sla-compliance-donut';
import { RequirementSlaHourlyCompliance } from './components/charts/SLA/requirement-sla-hourly-compliance/requirement-sla-hourly-compliance';
import { RequirementSlaPriorityCompliance } from './components/charts/SLA/requirement-sla-priority-compliance/requirement-sla-priority-compliance';
import { RequirementSlaTopCategories } from './components/charts/SLA/requirement-sla-top-categories/requirement-sla-top-categories';
import { RequirementSlaTypeCompliance } from './components/charts/SLA/requirement-sla-type-compliance/requirement-sla-type-compliance';
import { RequirementSlaParetoTable } from './components/charts/SLA/requirement-sla-pareto-table/requirement-sla-pareto-table';
import { RequirementSlaParetoChart } from './components/charts/SLA/requirement-sla-pareto-chart/requirement-sla-pareto-chart';
import { ImportacionCardComponent } from './components/pages/importaciones/importacion-card/importacion-card.component';
import { ImportacionesComponent } from './components/pages/importaciones/importaciones.component';
import { TendenciaTypeTrend } from './components/charts/SLA/incident-type-trend/incident-type-trend';
import { SlaSolutionTrend } from './components/charts/SLA/sla-solution-trend/sla-solution-trend';
import { SLAPareto } from './components/charts/SLA/sla-pareto/sla-pareto';
import { HomeMonthlyVolume } from './components/charts/Home/home-monthly-volume/home-monthly-volume';
import { HomeSlaEvolution } from './components/charts/Home/home-sla-evolution/home-sla-evolution';
import { AiChat } from './components/pages/ai-chat/ai-chat';
import { AiChatSidebar } from './components/pages/ai-chat/ai-chat-sidebar/ai-chat-sidebar';
import { AiChatMessages } from './components/pages/ai-chat/ai-chat-messages/ai-chat-messages';
import { AiChatComposer } from './components/pages/ai-chat/ai-chat-composer/ai-chat-composer';
import { RequirementCategorizationAudit } from './components/pages/requirement-categorization-audit/requirement-categorization-audit';
import { RequirementCategorizationDistribution } from './components/charts/Categorization/requirement-categorization-distribution/requirement-categorization-distribution';
import { RequirementCategorizationResolvers } from './components/charts/Categorization/requirement-categorization-resolvers/requirement-categorization-resolvers';
import { RequirementCategorizationSolutions } from './components/charts/Categorization/requirement-categorization-solutions/requirement-categorization-solutions';
import { RequirementCategorizationTicketsTable } from './components/charts/Categorization/requirement-categorization-tickets-table/requirement-categorization-tickets-table';
import { RequirementCategorizationResolversTable } from './components/charts/Categorization/requirement-categorization-resolvers-table/requirement-categorization-resolvers-table';
import { RequirementCategorizationMonthlyChart } from './components/charts/Categorization/requirement-categorization-monthly-chart/requirement-categorization-monthly-chart';
import { RequirementCategorizationMonthlyTable } from './components/charts/Categorization/requirement-categorization-monthly-table/requirement-categorization-monthly-table';
import { TicketExplorerTable } from './components/charts/ticket-explorer-table/ticket-explorer-table';
import { IncidentCauseAnalysis } from './components/pages/incident-cause-analysis/incident-cause-analysis';
import { IncidentAttributionDonut } from './components/charts/Consolidated/incident-attribution-donut/incident-attribution-donut';
import { IncidentAttributionComparison } from './components/charts/Consolidated/incident-attribution-comparison/incident-attribution-comparison';
import { IncidentCauseDistributionChart } from './components/charts/Consolidated/incident-cause-distribution-chart/incident-cause-distribution-chart';
import { IncidentCauseEvidenceTable } from './components/charts/Consolidated/incident-cause-evidence-table/incident-cause-evidence-table';
import { IncidentTopServersChart } from './components/charts/Consolidated/incident-top-servers-chart/incident-top-servers-chart';
import { IncidentCauseReport } from './components/charts/Consolidated/incident-cause-report/incident-cause-report';
import { DailyReport } from './components/pages/daily-report/daily-report';
import { DailyReportTable } from './components/charts/Report-Diary/daily-report-table/daily-report-table';
import { DailyReportChart } from './components/charts/Report-Diary/daily-report-chart/daily-report-chart';
import { TaskConsolidated } from './components/pages/task-consolidated/task-consolidated';
import { RequirementProductivityEvolution } from './components/charts/Consolidated/Productivity/requirement-productivity-evolution/requirement-productivity-evolution';
import { RequirementProductivityTable } from './components/charts/Consolidated/Productivity/requirement-productivity-table/requirement-productivity-table';
import { RequirementResolversMonthlyChart } from './components/charts/Consolidated/Productivity/requirement-resolvers-monthly-chart/requirement-resolvers-monthly-chart';
import { RequirementResolversMonthlyTable } from './components/charts/Consolidated/Productivity/requirement-resolvers-monthly-table/requirement-resolvers-monthly-table';
import { RequirementParallelAttentionChart } from './components/charts/Consolidated/Productivity/requirement-parallel-attention-chart/requirement-parallel-attention-chart';
import { RequirementParallelDetailsTable } from './components/charts/Consolidated/Productivity/requirement-parallel-details-table/requirement-parallel-details-table';
import { RequirementManualUpdatesChart } from './components/charts/Consolidated/Productivity/requirement-manual-updates-chart/requirement-manual-updates-chart';
import { RequirementManualUpdatesTable } from './components/charts/Consolidated/Productivity/requirement-manual-updates-table/requirement-manual-updates-table';
import { TicketsReportTimes } from './components/pages/tickets-report-times/tickets-report-times';
import { ReportTimesResolverChart } from './components/charts/Report-Times/report-times-resolver-chart/report-times-resolver-chart';
import { ReportTimesResolverTable } from './components/charts/Report-Times/report-times-resolver-table/report-times-resolver-table';
import { ReportTimesTicketExplorerDialog } from './components/charts/Report-Times/report-times-ticket-explorer-dialog/report-times-ticket-explorer-dialog';
import { ReportTimesProjectChart } from './components/charts/Report-Times/report-times-project-chart/report-times-project-chart';
import { ReportTimesProjectTable } from './components/charts/Report-Times/report-times-project-table/report-times-project-table';
import { RequirementCategorizationReport } from './components/charts/Consolidated/requirement-categorization-report/requirement-categorization-report';
import { TicketsReportTimesReport } from './components/charts/Consolidated/tickets-report-times-report/tickets-report-times-report';
import { ChangeConsolidated } from './components/pages/change-consolidated/change-consolidated';
import { ChangeActivitiesTable } from './components/charts/change-analysis/change-activities-table/change-activities-table';
import { ChangeHoursDetailTable } from './components/charts/change-analysis/change-hours-detail-table/change-hours-detail-table';
import { ChangeResolverHoursChart } from './components/charts/change-analysis/change-resolver-hours-chart/change-resolver-hours-chart';
import { ChangeMonthlyHoursChart } from './components/charts/change-analysis/change-monthly-hours-chart/change-monthly-hours-chart';
import { IncidentMonthlyReport } from './components/charts/Consolidated/incident-monthly-report/incident-monthly-report';
import { IncidentProjectReport } from './components/charts/Consolidated/incident-project-report/incident-project-report';
import { IncidentProjectMonthlyReport } from './components/charts/Consolidated/incident-project-monthly-report/incident-project-monthly-report';
import { IncidentRecurringAlertsReport } from './components/charts/Consolidated/incident-recurring-alerts-report/incident-recurring-alerts-report';
import { TicketsParallelAnalysis } from './components/pages/tickets-parallel-analysis/tickets-parallel-analysis';
import { ParallelResolverTicketExplorerDialog } from './components/charts/Paralelos/parallel-resolver-ticket-explorer-dialog/parallel-resolver-ticket-explorer-dialog';
import { ParallelResolverReport } from './components/charts/Paralelos/parallel-resolver-report/parallel-resolver-report';
import { ParallelResolverMonthlyTable } from './components/charts/Paralelos/parallel-resolver-monthly-table/parallel-resolver-monthly-table';
import { ParallelTicketDetailDialog } from './components/charts/Paralelos/parallel-ticket-detail-dialog/parallel-ticket-detail-dialog';
import { ParallelResolverRankingChart } from './components/charts/Paralelos/parallel-resolver-ranking-chart/parallel-resolver-ranking-chart';
import { ParallelTicketExplorerTable } from './components/charts/Paralelos/parallel-ticket-explorer-table/parallel-ticket-explorer-table';
import { ParallelProjectMonthlyTable } from './components/charts/Paralelos/parallel-project-monthly-table/parallel-project-monthly-table';
import { ParallelProjectMonthlyChart } from './components/charts/Paralelos/parallel-project-monthly-chart/parallel-project-monthly-chart';
import { RequirementTypeExplorerTable } from './components/charts/Consolidated/requirement-type-explorer-table/requirement-type-explorer-table';
import { RequirementTypeMonthlyChart } from './components/charts/Consolidated/Category/requirement-type-monthly-chart/requirement-type-monthly-chart';
import { RequirementTypeHoursTable } from './components/charts/Consolidated/Category/requirement-type-hours-table/requirement-type-hours-table';
import { RequirementClientHoursTable } from './components/charts/Consolidated/Category/requirement-client-hours-table/requirement-client-hours-table';
import { RequirementTypeMonthlyTable } from './components/charts/Consolidated/Category/requirement-type-monthly-table/requirement-type-monthly-table';
import { Ocupability } from './components/pages/ocupability/ocupability';
import { OcupabilityMonthlySummaryChart } from './components/charts/Ocupability/ocupability-monthly-summary-chart/ocupability-monthly-summary-chart';
import { OcupabilityResolverChart } from './components/charts/Ocupability/ocupability-resolver-chart/ocupability-resolver-chart';
import { OcupabilityProjectChart } from './components/charts/Ocupability/ocupability-project-chart/ocupability-project-chart';
import { OcupabilityResolverTable } from './components/charts/Ocupability/ocupability-resolver-table/ocupability-resolver-table';
import { OcupabilityProjectTable } from './components/charts/Ocupability/ocupability-project-table/ocupability-project-table';
import { OcupabilityReport } from './components/charts/Ocupability/ocupability-report/ocupability-report';
import { ParallelTicketTimelineChart } from './components/charts/Paralelos/parallel-ticket-timeline-chart/parallel-ticket-timeline-chart';
import { ParallelResolverDurationTable } from './components/charts/Paralelos/parallel-resolver-duration-table/parallel-resolver-duration-table';
import { N1Cedsp } from './components/pages/n1-cedsp/n1-cedsp';
import { N1CedspMonthlySummaryChart } from './components/charts/N1CEDSP/n1-cedsp-monthly-summary-chart/n1-cedsp-monthly-summary-chart';
import { N1CedspResolverChart } from './components/charts/N1CEDSP/n1-cedsp-resolver-chart/n1-cedsp-resolver-chart';
import { N1CedspResolverTable } from './components/charts/N1CEDSP/n1-cedsp-resolver-table/n1-cedsp-resolver-table';
import { N1CedspTicketExplorer } from './components/charts/N1CEDSP/n1-cedsp-ticket-explorer/n1-cedsp-ticket-explorer';
import { N1CedspProjectChart } from './components/charts/N1CEDSP/n1-cedsp-project-chart/n1-cedsp-project-chart';
import { N1CedspProjectTable } from './components/charts/N1CEDSP/n1-cedsp-project-table/n1-cedsp-project-table';
import { OcupabilityTicketExplorer } from './components/charts/Ocupability/ocupability-ticket-explorer/ocupability-ticket-explorer';
import { OcupabilityTicketExplorerDialog } from './components/charts/Ocupability/ocupability-ticket-explorer-dialog/ocupability-ticket-explorer-dialog';
import { ThemeToggle } from './components/theme-toggle/theme-toggle';

import { Automatizaciones } from './components/pages/automatizaciones/automatizaciones';
import { RemoteBrowserDialog } from './components/pages/automatizaciones/remote-browser-dialog/remote-browser-dialog';
import { FormsModule } from '@angular/forms';

@NgModule({
  declarations: [
    App,
    Home,
    ThemeToggle,
    Login,
    Sidenav,
    Landing,
    Body,
    IncidentSla,
    KpiCard,
    SlaSolutionTrend,
    VolumeMonth,
    ProjectExplorerTable,
    SLAPareto,
    TendenciaTypeTrend,
    ResolverPerformance,
    RequirementSla,
    RequirementSlaSolutionTrend,
    ProjectParticipation,
    HomeMonthlyVolume,
    HomeSlaEvolution,
    HomeExecutiveSummary,
    IncidentConsolidated,
    CategoryDistribution,
    ProjectMonthlyTop,
    PriorityMonthlyStack,
    RequirementConsolidated,
    ResolverPerformanceTable,
    DescriptionMonthExplorer,
    TechnicalEventsTable,
    IncidentPercentageBars,
    TopDescriptionProject,
    TopTechnicalDetails,
    ResolverMonthlyTickets,
    RequirementSlaTypeExplorer,
    RequirementSlaComplianceDonut,
    RequirementSlaHourlyCompliance,
    RequirementSlaPriorityCompliance,
    RequirementSlaTopCategories,
    RequirementSlaTypeCompliance,
    RequirementSlaParetoTable,
    RequirementSlaParetoChart,
    ImportacionCardComponent,
    ImportacionesComponent,
    Automatizaciones,
    RemoteBrowserDialog,
    AiChat,
    AiChatSidebar,
    AiChatMessages,
    AiChatComposer,
    RequirementCategorizationAudit,
    RequirementCategorizationDistribution,
    RequirementCategorizationResolvers,
    RequirementCategorizationSolutions,
    RequirementCategorizationTicketsTable,
    RequirementCategorizationResolversTable,
    RequirementCategorizationMonthlyChart,
    RequirementCategorizationMonthlyTable,
    TicketExplorerTable,
    IncidentCauseAnalysis,
    IncidentAttributionDonut,
    IncidentAttributionComparison,
    IncidentCauseDistributionChart,
    IncidentCauseEvidenceTable,
    IncidentTopServersChart,
    IncidentCauseReport,
    DailyReport,
    DailyReportTable,
    DailyReportChart,
    TaskConsolidated,
    RequirementProductivityEvolution,
    RequirementProductivityTable,
    RequirementResolversMonthlyChart,
    RequirementResolversMonthlyTable,
    RequirementParallelAttentionChart,
    RequirementParallelDetailsTable,
    RequirementManualUpdatesChart,
    RequirementManualUpdatesTable,
    TicketsReportTimes,
    ReportTimesResolverChart,
    ReportTimesResolverTable,
    ReportTimesTicketExplorerDialog,
    ReportTimesProjectChart,
    ReportTimesProjectTable,
    RequirementCategorizationReport,
    TicketsReportTimesReport,
    ChangeConsolidated,
    ChangeActivitiesTable,
    ChangeHoursDetailTable,
    ChangeResolverHoursChart,
    ChangeMonthlyHoursChart,
    IncidentMonthlyReport,
    IncidentProjectReport,
    IncidentProjectMonthlyReport,
    IncidentRecurringAlertsReport,
    TicketsParallelAnalysis,
    ParallelResolverMonthlyTable,
    ParallelResolverTicketExplorerDialog,
    ParallelResolverReport,
    ParallelTicketDetailDialog,
    ParallelResolverRankingChart,
    ParallelResolverDurationTable,
    ParallelTicketExplorerTable,
    ParallelProjectMonthlyTable,
    ParallelProjectMonthlyChart,
    RequirementTypeExplorerTable,
    RequirementTypeMonthlyChart,
    RequirementTypeHoursTable,
    RequirementClientHoursTable,
    RequirementTypeMonthlyTable,
    Ocupability,
    OcupabilityMonthlySummaryChart,
    OcupabilityResolverChart,
    OcupabilityProjectChart,
    OcupabilityResolverTable,
    OcupabilityProjectTable,
    OcupabilityReport,
    OcupabilityTicketExplorer,
    ParallelTicketTimelineChart,
    N1Cedsp,
    N1CedspMonthlySummaryChart,
    N1CedspResolverChart,
    N1CedspResolverTable,
    N1CedspTicketExplorer,
    N1CedspProjectChart,
    N1CedspProjectTable,
    OcupabilityTicketExplorerDialog,
  ],
  imports: [
    BrowserAnimationsModule,
    BrowserModule,
    HttpClientModule,
    ReactiveFormsModule,
    FormsModule,
    RouterModule,
    BaseChartDirective,
    CommonModule,
    MaterialModule,
    AppRoutingModule,
  ],

  providers: [
    provideClientHydration(),
    provideAnimationsAsync(),
    provideBrowserGlobalErrorListeners(),
    {
      provide: MAT_DATE_LOCALE,
      useValue: 'es-PE',
    },
    provideCharts(withDefaultRegisterables()),
  ],
  bootstrap: [App],
})
export class AppModule { }
