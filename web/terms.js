// Labels shared by the editor, the report and its text summary.
export const directions = { input: '輸入', output: '輸出', changing: '雙向', tables: '表格' };
export const kinds = {
  semantic_change: '語意變更', add: '新增欄位', remove: '移除欄位',
  type_change: '型別變更', add_enum_value: '新增列舉值', retire: '操作下架'
};
export const modes = { off: '停用', llm: '直連 LLM', a2a: '外部 Agent · A2A', corgi: 'Corgi Agent' };
export const verdicts = { affected: '有影響', unknown: '待確認', excluded: '已排除' };
