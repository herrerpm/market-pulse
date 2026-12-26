const state = {
  step: 0,
  mode: null,
  // Mode A — best location for a business
  sector: null,
  businessType: null,
  customLabel: null,
  customScian: null,
  customKeywords: null,
  municipalities: [],
  wIsc: 0, wIad: 0, wInc: 0,
  businessTypes: {},
  muniList: [],
  results: null,
  // Mode B — best business for a location
  bMuni: null,
  bColonia: null,
  bWIsc: 0, bWIad: 0, bWInc: 0,
  bRadius: 1.5,
  bZoneList: [],
  bFilteredZones: [],
  bizResults: null,
};

let lastAiMatch = null;
let mainMap = null;
let zoneDetailMap = null;
let bizMap = null;
