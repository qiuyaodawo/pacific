import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

export type AppLanguage = "en" | "zh";

const STORAGE_KEY = "pacific.language";

const translations = {
  en: {
    // TopBar & Navigation
    "nav.workbench": "Workbench",
    "nav.settings": "Settings",
    "nav.themeToggle": "Switch color theme",
    "nav.openCanvas": "Show Canvas",
    "nav.closeCanvas": "Hide Canvas",
    "nav.backToWorkbench": "Back to Workbench",
    "nav.workspace": "Workspace",
    "nav.noWorkspaces": "No workspaces",
    "nav.newWorkspace": "New Workspace",
    "nav.desktop": "Desktop",
    "nav.web": "Web",
    "nav.mobile.player": "Player & Media",
    "nav.mobile.chat": "Research Stream",
    "nav.mobile.canvas": "Artifact Canvas",

    // Workspace Dialog
    "workspace.createTitle": "New Workspace",
    "workspace.createDescription":
      "Group related videos, transcripts, and research sessions.",
    "workspace.nameLabel": "Name",
    "workspace.namePlaceholder": "e.g. Distributed Systems Lectures",
    "workspace.descLabel": "Description (optional)",
    "workspace.descPlaceholder": "Notes on this research collection",
    "workspace.nameRequired": "Workspace name is required.",
    "workspace.createFailed": "Failed to create workspace",
    "workspace.creating": "Creating...",
    "workspace.create": "Create",
    "workspace.selectFirst": "Create or select a workspace first.",
    "workspace.defaultSessionTitle": "Research Session",

    // Common
    "common.cancel": "Cancel",
    "common.available": "Available",
    "common.unavailable": "Unavailable",
    "common.active": "Active",
    "common.done": "done",
    "common.running": "running",

    // Settings Page
    "settings.title": "Settings",
    "settings.subtitle":
      "Configure application language, agent runtime, and retrieval strategy.",
    "settings.language.title": "Application Language",
    "settings.language.description":
      "Choose the display language for the Pacific interface.",
    "settings.language.en.name": "English",
    "settings.language.en.detail": "English interface",
    "settings.language.zh.name": "中文 (简体)",
    "settings.language.zh.detail": "Simplified Chinese interface",
    "settings.theme.title": "Appearance",
    "settings.theme.description":
      "Switch between sunlit editorial Light Mode and calm charcoal Dark Mode.",
    "settings.theme.light.name": "Light",
    "settings.theme.light.detail": "Sunlit studio canvas",
    "settings.theme.dark.name": "Dark",
    "settings.theme.dark.detail": "Deep charcoal slate",
    "settings.theme.system.name": "System",
    "settings.theme.system.detail": "Match OS appearance",
    "settings.runtime.title": "Agent Runtime",
    "settings.runtime.description":
      "Select the execution engine used to orchestrate video research turns.",
    "settings.runtime.unavailableReason": "Unavailable",
    "settings.retriever.title": "Retriever Strategy",
    "settings.retriever.description":
      "Select how Pacific searches transcripts, chapters, and video context.",
    "settings.savedHint": "Changes are saved automatically and applied to new turns.",

    // MediaList
    "media.heading": "Media",
    "media.refreshTitle": "Refresh media status",
    "media.importLocal": "Import Local",
    "media.importUrl": "Import URL",
    "media.empty":
      "No videos in this workspace yet. Import a local file or URL to begin.",
    "media.status.ready": "ready",
    "media.status.parsing": "parsing",
    "media.status.pending": "pending",
    "media.status.failed": "failed",
    "media.localDialog.title": "Import Local Video",
    "media.localDialog.description":
      "Enter a server-accessible file path to index and stream.",
    "media.localDialog.pathLabel": "File Path",
    "media.localDialog.pathPlaceholder": "e.g. D:/videos/lecture01.mp4",
    "media.localDialog.titleLabel": "Title (optional)",
    "media.localDialog.titlePlaceholder": "Defaults to filename",
    "media.localDialog.pathRequired": "File path is required.",
    "media.localDialog.failed": "Failed to import local file",
    "media.localDialog.pickFailed": "Failed to pick local video",
    "media.urlDialog.title": "Import Video URL",
    "media.urlDialog.description":
      "Paste a Bilibili or YouTube URL to download and index.",
    "media.urlDialog.urlLabel": "Video URL",
    "media.urlDialog.urlPlaceholder": "https://www.youtube.com/watch?v=...",
    "media.urlDialog.titleLabel": "Title (optional)",
    "media.urlDialog.titlePlaceholder": "Optional display title",
    "media.urlDialog.urlRequired": "Video URL is required.",
    "media.urlDialog.failed": "Failed to import URL",
    "media.importing": "Importing...",
    "media.import": "Import",

    // VideoPlayer
    "player.selectVideo": "Select a video to play",
    "player.noVideoSelected": "No video selected",
    "player.switchMedia": "Switch media",
    "player.expandVideo": "Expand video to center",
    "player.collapseVideo": "Dock video to left sidebar",
    "player.playPause": "Play or pause video",
    "player.toggleMute": "Toggle mute",
    "player.seekTimeline": "Seek playback position",
    "player.tab.chapters": "Chapters",
    "player.tab.keyframes": "Keyframes",
    "player.tab.media": "Media",
    "player.tab.skills": "Skills",

    // KeyframeFilmstrip
    "keyframes.heading": "Keyframes",
    "keyframes.attachTitle": "Attach selected time range to chat",
    "keyframes.attach": "Attach",
    "keyframes.empty": "No keyframes extracted yet.",
    "keyframes.start": "Start",
    "keyframes.end": "End",
    "keyframes.rangeStartAria": "Range start",
    "keyframes.rangeEndAria": "Range end",

    // ChapterList
    "chapters.heading": "Chapters",
    "chapters.empty": "No semantic chapters indexed yet.",

    // SkillLauncher
    "skills.heading": "Skills",
    "skills.reloadTitle": "Reload skills",
    "skills.empty": "No skills loaded.",

    // ChatPane
    "chat.heading": "Research Stream",
    "chat.emptyTitle": "Ask a question or launch a Skill",
    "chat.emptyBodyPrefix":
      "Select a video on the left, optionally pin a keyframe range, and ask about concepts, timestamps, or visual details on screen. Citations appear as clickable",
    "chat.emptyBodySuffix": "links.",
    "chat.you": "You",
    "chat.streaming": "Streaming...",
    "chat.analyzing": "Analyzing video context...",
    "chat.range": "Range",
    "chat.removeRange": "Remove range",
    "chat.skill": "Skill",
    "chat.clearSkill": "Clear skill",
    "chat.inputPlaceholder":
      "Ask about this video, compare concepts, or run a skill...",
    "chat.stop": "Stop",
    "chat.send": "Send",
    "chat.model.label": "Model",
    "chat.model.default": "Codex Default",
    "chat.streamFailed": "Stream failed",
    "chat.resumeFailed": "Resume failed",

    // Chat subcomponents
    "chat.plan.title": "Execution Plan",
    "chat.plan.awaiting": "Awaiting confirmation",
    "chat.plan.approve": "Approve & Run",
    "chat.tool.arguments": "Arguments",
    "chat.tool.result": "Result",
    "chat.frame.title": "VLM Frame Inspection",
    "chat.frame.query": "Query:",
    "chat.frame.seekTo": "Seek to",
    "chat.frame.showObservation": "Show visual observation",
    "chat.frame.hideObservation": "Hide visual observation",
    "chat.claims.verified": "Claims verified:",
    "chat.claims.hideIssues": "Hide issues",
    "chat.claims.viewIssues": "View issues",

    // CanvasPane & Renderers
    "canvas.heading": "Artifact Canvas",
    "canvas.versionAria": "Artifact version",
    "canvas.exportFormatAria": "Export format",
    "canvas.exporter.markdown": "Markdown + Frames",
    "canvas.exporter.obsidian": "Obsidian Note",
    "canvas.exporter.json": "JSON Export",
    "canvas.exporting": "Exporting...",
    "canvas.export": "Export",
    "canvas.exportFailed": "Export failed",
    "canvas.emptyTitle": "No artifact generated yet",
    "canvas.emptyBody":
      "Run a Skill or ask for a structured report, study deck, or cross-video comparison to populate this canvas.",
    "canvas.report.defaultTitle": "Research Report",
    "canvas.report.section": "Section",
    "canvas.report.takeaways": "Key Takeaways",
    "canvas.deck.defaultTitle": "Study Deck",
    "canvas.deck.notes": "Notes",
    "canvas.deck.flashcards": "Flashcards",
    "canvas.deck.noNotes": "No study notes in this deck.",
    "canvas.deck.note": "Note",
    "canvas.deck.noCards": "No flashcards in this deck.",
    "canvas.deck.answer": "Answer",
    "canvas.deck.question": "Question",
    "canvas.deck.clickToFlip": "Click to flip",
    "canvas.deck.previous": "Previous",
    "canvas.deck.next": "Next",
    "canvas.matrix.defaultTitle": "Comparison Matrix",
    "canvas.matrix.criterion": "Criterion",
    "canvas.matrix.empty": "No comparison rows available.",
    "canvas.matrix.recommendation": "Recommendation",
  },
  zh: {
    // TopBar & Navigation
    "nav.workbench": "工作台",
    "nav.settings": "设置",
    "nav.themeToggle": "切换深浅主题",
    "nav.openCanvas": "展开画布",
    "nav.closeCanvas": "收起画布",
    "nav.backToWorkbench": "返回工作台",
    "nav.workspace": "工作区",
    "nav.noWorkspaces": "暂无工作区",
    "nav.newWorkspace": "新建工作区",
    "nav.desktop": "桌面端",
    "nav.web": "网页端",
    "nav.mobile.player": "播放器与媒体",
    "nav.mobile.chat": "研究对话",
    "nav.mobile.canvas": "产物画布",

    // Workspace Dialog
    "workspace.createTitle": "新建工作区",
    "workspace.createDescription": "将相关的视频、字幕和研究会话归类管理。",
    "workspace.nameLabel": "名称",
    "workspace.namePlaceholder": "例如：分布式系统课程",
    "workspace.descLabel": "描述（可选）",
    "workspace.descPlaceholder": "关于此研究合集的备注",
    "workspace.nameRequired": "请输入工作区名称。",
    "workspace.createFailed": "创建工作区失败",
    "workspace.creating": "创建中...",
    "workspace.create": "创建",
    "workspace.selectFirst": "请先创建或选择一个工作区。",
    "workspace.defaultSessionTitle": "研究会话",

    // Common
    "common.cancel": "取消",
    "common.available": "可用",
    "common.unavailable": "不可用",
    "common.active": "当前选中",
    "common.done": "已完成",
    "common.running": "运行中",

    // Settings Page
    "settings.title": "设置",
    "settings.subtitle": "配置应用显示语言、Agent 运行时与检索策略。",
    "settings.language.title": "应用语言",
    "settings.language.description": "选择 Pacific 界面的显示语言。",
    "settings.language.en.name": "English",
    "settings.language.en.detail": "英文界面",
    "settings.language.zh.name": "中文 (简体)",
    "settings.language.zh.detail": "简体中文界面",
    "settings.theme.title": "外观主题",
    "settings.theme.description": "在明亮浅色工作室与深炭灰深色模式之间切换。",
    "settings.theme.light.name": "浅色模式",
    "settings.theme.light.detail": "明亮清爽的编辑画布",
    "settings.theme.dark.name": "深色模式",
    "settings.theme.dark.detail": "护眼深炭灰界面",
    "settings.theme.system.name": "跟随系统",
    "settings.theme.system.detail": "自动匹配操作系统外观",
    "settings.runtime.title": "运行时 (Runtime)",
    "settings.runtime.description":
      "选择用于编排视频研究与工具调用的 Agent 执行引擎。",
    "settings.runtime.unavailableReason": "当前不可用",
    "settings.retriever.title": "检索器 (Retriever)",
    "settings.retriever.description":
      "选择检索视频字幕、章节与上下文的策略。",
    "settings.savedHint": "设置会自动保存，并在后续对话轮次中生效。",

    // MediaList
    "media.heading": "媒体列表",
    "media.refreshTitle": "刷新媒体状态",
    "media.importLocal": "导入本地",
    "media.importUrl": "导入链接",
    "media.empty": "当前工作区暂无视频，请导入本地文件或视频链接开始。",
    "media.status.ready": "就绪",
    "media.status.parsing": "解析中",
    "media.status.pending": "等待中",
    "media.status.failed": "失败",
    "media.localDialog.title": "导入本地视频",
    "media.localDialog.description": "输入服务端可访问的文件路径以建立索引并播放。",
    "media.localDialog.pathLabel": "文件路径",
    "media.localDialog.pathPlaceholder": "例如：D:/videos/lecture01.mp4",
    "media.localDialog.titleLabel": "标题（可选）",
    "media.localDialog.titlePlaceholder": "默认使用文件名",
    "media.localDialog.pathRequired": "请输入文件路径。",
    "media.localDialog.failed": "导入本地文件失败",
    "media.localDialog.pickFailed": "选择本地视频失败",
    "media.urlDialog.title": "导入视频链接",
    "media.urlDialog.description": "粘贴 Bilibili 或 YouTube 链接以下载并建立索引。",
    "media.urlDialog.urlLabel": "视频链接",
    "media.urlDialog.urlPlaceholder": "https://www.youtube.com/watch?v=...",
    "media.urlDialog.titleLabel": "标题（可选）",
    "media.urlDialog.titlePlaceholder": "可选的显示标题",
    "media.urlDialog.urlRequired": "请输入视频链接。",
    "media.urlDialog.failed": "导入链接失败",
    "media.importing": "导入中...",
    "media.import": "导入",

    // VideoPlayer
    "player.selectVideo": "请选择一个视频进行播放",
    "player.noVideoSelected": "未选择视频",
    "player.switchMedia": "切换视频",
    "player.expandVideo": "扩展视频到中央",
    "player.collapseVideo": "收起视频到左侧",
    "player.playPause": "播放或暂停",
    "player.toggleMute": "静音切换",
    "player.seekTimeline": "拖动进度条",
    "player.tab.chapters": "章节",
    "player.tab.keyframes": "关键帧",
    "player.tab.media": "媒体",
    "player.tab.skills": "技能",

    // KeyframeFilmstrip
    "keyframes.heading": "关键帧",
    "keyframes.attachTitle": "将所选时间范围附加到对话",
    "keyframes.attach": "附加",
    "keyframes.empty": "尚未提取关键帧。",
    "keyframes.start": "起点",
    "keyframes.end": "终点",
    "keyframes.rangeStartAria": "范围起点",
    "keyframes.rangeEndAria": "范围终点",

    // ChapterList
    "chapters.heading": "章节目录",
    "chapters.empty": "尚未生成语义章节索引。",

    // SkillLauncher
    "skills.heading": "技能 (Skills)",
    "skills.reloadTitle": "重新加载技能",
    "skills.empty": "未加载任何技能。",

    // ChatPane
    "chat.heading": "研究对话",
    "chat.emptyTitle": "提出问题或启动技能",
    "chat.emptyBodyPrefix":
      "在左侧选择视频，可选定关键帧时间范围，随后针对概念、时间点或画面细节提问。引用将以可点击的",
    "chat.emptyBodySuffix": "链接展示。",
    "chat.you": "你",
    "chat.streaming": "生成中...",
    "chat.analyzing": "正在分析视频上下文...",
    "chat.range": "范围",
    "chat.removeRange": "移除范围",
    "chat.skill": "技能",
    "chat.clearSkill": "清除技能",
    "chat.inputPlaceholder": "针对当前视频提问、对比概念或运行技能...",
    "chat.stop": "停止",
    "chat.send": "发送",
    "chat.model.label": "模型",
    "chat.model.default": "Codex 默认",
    "chat.streamFailed": "流式响应失败",
    "chat.resumeFailed": "恢复执行失败",

    // Chat subcomponents
    "chat.plan.title": "执行计划",
    "chat.plan.awaiting": "等待确认",
    "chat.plan.approve": "确认并执行",
    "chat.tool.arguments": "参数",
    "chat.tool.result": "结果",
    "chat.frame.title": "视觉帧检查 (VLM)",
    "chat.frame.query": "查询：",
    "chat.frame.seekTo": "跳转到",
    "chat.frame.showObservation": "查看视觉观察",
    "chat.frame.hideObservation": "收起视觉观察",
    "chat.claims.verified": "断言核验：",
    "chat.claims.hideIssues": "收起问题",
    "chat.claims.viewIssues": "查看问题",

    // CanvasPane & Renderers
    "canvas.heading": "产物画布",
    "canvas.versionAria": "产物版本",
    "canvas.exportFormatAria": "导出格式",
    "canvas.exporter.markdown": "Markdown + 关键帧",
    "canvas.exporter.obsidian": "Obsidian 笔记",
    "canvas.exporter.json": "JSON 导出",
    "canvas.exporting": "导出中...",
    "canvas.export": "导出",
    "canvas.exportFailed": "导出失败",
    "canvas.emptyTitle": "暂未生成产物",
    "canvas.emptyBody":
      "运行技能或请求生成结构化报告、学习卡片组或跨视频对比矩阵，即可在此画布查看。",
    "canvas.report.defaultTitle": "研究报告",
    "canvas.report.section": "章节",
    "canvas.report.takeaways": "核心要点",
    "canvas.deck.defaultTitle": "学习卡片组",
    "canvas.deck.notes": "笔记",
    "canvas.deck.flashcards": "闪卡",
    "canvas.deck.noNotes": "当前卡片组暂无学习笔记。",
    "canvas.deck.note": "笔记",
    "canvas.deck.noCards": "当前卡片组暂无闪卡。",
    "canvas.deck.answer": "答案",
    "canvas.deck.question": "问题",
    "canvas.deck.clickToFlip": "点击翻转",
    "canvas.deck.previous": "上一张",
    "canvas.deck.next": "下一张",
    "canvas.matrix.defaultTitle": "对比矩阵",
    "canvas.matrix.criterion": "维度",
    "canvas.matrix.empty": "暂无对比数据。",
    "canvas.matrix.recommendation": "总结建议",
  },
} as const;

export type TranslationKey = keyof typeof translations.en;

interface I18nContextValue {
  lang: AppLanguage;
  setLang: (lang: AppLanguage) => void;
  t: (key: TranslationKey) => string;
}

const I18nContext = createContext<I18nContextValue | null>(null);

function detectInitialLanguage(): AppLanguage {
  try {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    if (stored === "en" || stored === "zh") {
      return stored;
    }
    if (typeof navigator !== "undefined" && navigator.language.toLowerCase().startsWith("zh")) {
      return "zh";
    }
  } catch {
    // Ignore storage access errors
  }
  return "en";
}

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<AppLanguage>(detectInitialLanguage);

  const setLang = useCallback((next: AppLanguage) => {
    setLangState(next);
    try {
      window.localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // Ignore storage access errors
    }
  }, []);

  useEffect(() => {
    document.documentElement.lang = lang === "zh" ? "zh-CN" : "en";
  }, [lang]);

  const t = useCallback(
    (key: TranslationKey): string => translations[lang][key] ?? translations.en[key],
    [lang],
  );

  const value = useMemo(() => ({ lang, setLang, t }), [lang, setLang, t]);

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18nContextValue {
  const ctx = useContext(I18nContext);
  if (!ctx) {
    throw new Error("useI18n must be used within a LanguageProvider");
  }
  return ctx;
}
