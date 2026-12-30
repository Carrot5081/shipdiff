import * as echarts from 'echarts/core';
import { BarChart, HeatmapChart, ScatterChart } from 'echarts/charts';
import {
  GridComponent,
  MarkAreaComponent,
  TooltipComponent,
  VisualMapComponent,
} from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';

echarts.use([
  BarChart,
  HeatmapChart,
  ScatterChart,
  GridComponent,
  MarkAreaComponent,
  TooltipComponent,
  VisualMapComponent,
  CanvasRenderer,
]);

export interface EChartsAppleTheme {
  canvas: string;
  surface: string;
  ink1: string;
  ink2: string;
  ink3: string;
  blue: string;
  green: string;
  amber: string;
  red: string;
  axisLine: string;
  splitLine: string;
  tooltipBg: string;
  tooltipBorder: string;
  tooltipText: string;
  markAreaAmber: string;
  heatmapRange: string[];
  heatmapBorder: string;
  heatmapTextLight: string;
  heatmapTextDark: string;
  selectedBorder: string;
  auditedRing: string;
}

export function getEChartsTheme(isDark: boolean): EChartsAppleTheme {
  if (isDark) {
    return {
      canvas: '#000000',
      surface: '#1C1C1E',
      ink1: '#F5F5F7',
      ink2: '#A1A1A6',
      ink3: '#8E8E93',
      blue: '#2997FF',
      green: '#30D158',
      amber: '#FF9F0A',
      red: '#FF453A',
      axisLine: 'rgba(255, 255, 255, 0.12)',
      splitLine: 'rgba(255, 255, 255, 0.08)',
      tooltipBg: 'rgba(28, 28, 30, 0.96)',
      tooltipBorder: 'rgba(255, 255, 255, 0.14)',
      tooltipText: '#F5F5F7',
      markAreaAmber: 'rgba(255, 159, 10, 0.12)',
      heatmapRange: ['#242426', '#163556', '#1C5793', '#2997FF', '#5AB2FF'],
      heatmapBorder: '#1C1C1E',
      heatmapTextLight: '#FFFFFF',
      heatmapTextDark: '#F5F5F7',
      selectedBorder: '#FFFFFF',
      auditedRing: 'rgba(255, 255, 255, 0.55)',
    };
  }
  return {
    canvas: '#F5F5F7',
    surface: '#FFFFFF',
    ink1: '#1D1D1F',
    ink2: '#6E6E73',
    ink3: '#86868B',
    blue: '#0071E3',
    green: '#1E8E3E',
    amber: '#B25E09',
    red: '#D70015',
    axisLine: 'rgba(0, 0, 0, 0.08)',
    splitLine: 'rgba(0, 0, 0, 0.05)',
    tooltipBg: 'rgba(255, 255, 255, 0.98)',
    tooltipBorder: 'rgba(0, 0, 0, 0.08)',
    tooltipText: '#1D1D1F',
    markAreaAmber: 'rgba(178, 94, 9, 0.08)',
    heatmapRange: ['#F2F3F5', '#D6E8FC', '#8FC2F8', '#3B95F2', '#0071E3'],
    heatmapBorder: '#FFFFFF',
    heatmapTextLight: '#FFFFFF',
    heatmapTextDark: '#1D1D1F',
    selectedBorder: '#1D1D1F',
    auditedRing: 'rgba(29, 29, 31, 0.40)',
  };
}

export { echarts };
