import { resolve } from '$app/paths'
import {
	HEIGHT,
	PURPOSE,
	FEASIBILITYCLASS,
	RARESPP,
	TROUT,
	SALMONID_ESU,
	SALMONID_ESU_COUNT,
	STREAMORDER,
	INTERMITTENT,
	CANAL,
	GAINMILES,
	MAINSTEM_GAINMILES,
	ANNUAL_FLOW,
	HAZARD,
	CONDITION,
	PASSABILITY,
	LOWHEAD_DAM,
	YEARCOMPLETED,
	CROSSING_TYPE,
	ROAD_TYPE,
	CONSTRICTION,
	WATERBODY_SIZECLASS,
	PERCENT_UNALTERED,
	PERCENT_RESILIENT,
	PERCENT_COLD,
	HASPASSAGEFACILITY_CLASS,
	PASSAGEFACILITY_CLASS,
	OWNERTYPE,
	BARRIEROWNERTYPE,
	FERC_REGULATED,
	STATE_REGULATED,
	NRCSDAM,
	FEDREGULATORYAGENCYGROUP,
	WATER_RIGHT,
	BOOLEAN_FIELD,
	DOWNSTREAM_OCEAN_MILES,
	DOWNSTREAM_OCEAN_SMALL_BARRIERS_DOMAIN,
	DISADVANTAGED_COMMUNITY,
	INVASIVE_NETWORK,
	FISH_HABITAT_PARTNERSHIPS,
	COST_CLASS,
	UNALTERED_WATERBODY_CLASS,
	UNALTERED_WETLAND_CLASS,
	DIADROMOUS_HABITAT,
	WILDSCENIC_RIVER,
	YEAR_SURVEYED_BINS,
	EPA_CAUSE_CODES,
	LICENSE_EXPIRATION,
	EMERGENCY_ACTION_PLAN,
	NACC_PROTOCOL,
	CRITICAL_HABITAT,
	MIGRATORY_FISH_RICHNESS,
	SGCN_FISH_RICHNESS
} from '#lib/config/constants.js'
import { getEntries, hasDiadromousData } from './common'

// Each filter needs to have a dimension above that matches the key here
export const combinedBarriers = [
	{
		id: 'social_benefits',
		title: 'Social Benefits & Partners',
		filters: [
			{
				field: 'feasibilityclass',
				title: 'Dam feasibility & conservation benefit',
				help: 'Feasibility is based on further reconnaissance to evaluate individual barriers. Values are provided only for those that have been evaluated. There may be more feasible or infeasible dams than are indicated above.',
				hideMissingValues: true,
				...getEntries(FEASIBILITYCLASS)
			},
			{
				field: 'disadvantagedcommunity',
				title: 'Climate and environmental justice',
				help: 'Within a disadvantaged community as defined by the Climate and Environmental Justice Screening tool.  These include overburdened and underserved Census tracts and American Indian and Alaska Native areas as defined by the Census.',
				sort: false,
				hideIfEmpty: true,
				isArray: true,
				labels: Object.values(DISADVANTAGED_COMMUNITY),
				values: Object.keys(DISADVANTAGED_COMMUNITY)
			},
			{
				field: 'fishhabitatpartnership',
				title: 'Fish Habitat Partnerships working in area',
				help: '',
				sort: false,
				hideMissingValues: true,
				hideIfEmpty: true,
				isArray: true,
				labels: Object.values(FISH_HABITAT_PARTNERSHIPS).map(({ name }) => name),
				values: Object.keys(FISH_HABITAT_PARTNERSHIPS)
			},
			{
				field: 'fatalityclass',
				title: 'Fatalities have been recorded at dam',
				help: 'Fatality information is only available for a small number of dams.',
				sort: false,
				hideEmpty: false,
				...getEntries(BOOLEAN_FIELD)
			}
		]
	},
	{
		id: 'conservation_benefits',
		title: 'Conservation benefits',
		filters: [
			{
				field: 'passability',
				title: 'Passability',
				sort: false,
				hideMissingValues: true,
				help: 'Passability information is only available for a small number of dams. Not all data sources recorded this information. Partial passability includes any dam or surveyed road/stream crossing where some passability was indicated using a barrier assessment protocol.',
				...getEntries(PASSABILITY)
			},
			{
				field: 'gainmilesclass',
				title: 'Miles gained',
				...getEntries(GAINMILES)
			},
			{
				field: 'mainstemgainmilesclass',
				title: 'Mainstem miles gained',
				help: 'Upstream mainstem networks include the stream reaches upstream that are the same stream order as the one associated with this barrier with at least 1 square mile of drainage area. Downstream mainstem networks are based on the linear flow direction through the same stream order from this barrier to the next barrier downstream, a change in stream order, or the downstream-most point on the network.',
				...getEntries(MAINSTEM_GAINMILES)
			},
			{
				field: 'percentunalteredclass',
				title: 'Percent of upstream network in unaltered stream channels',
				sort: false,
				help: 'Altered reaches are those specifically identified in NHD or the National Wetlands Inventory as altered (canal / ditch, within a reservoir, or other channel alteration); this status is not consistently available for all stream reaches.',
				...getEntries(PERCENT_UNALTERED)
			},
			{
				field: 'wildscenicriver',
				title: 'Near a Wild & Scenic River',
				sort: false,
				help: 'Wild & Scenic river corridors are extracted from the Protected Areas Database of the U.S. (v4).  Barriers are considered near a Wild & Scenic River if they are within 250 meters but outside a corridor.',
				...getEntries(WILDSCENIC_RIVER)
			},
			{
				field: 'wilderness',
				title: 'Within a designated wilderness area',
				sort: false,
				help: 'Wilderness areas are extracted from the Protected Areas Database of the U.S. (v4).',
				...getEntries(BOOLEAN_FIELD)
			},
			{
				field: 'criticalhabitatclass',
				title: 'On or near designated critical habitat',
				sort: false,
				help: 'Based on mapping designated critical habitat for Threatened and Endangered aquatic animal species to NHDPlusHR flowlines.  This should be interpreted as a reasonable approximation of critical habitat but does not necessarily exactly match the designated legal bounds of critical habitat, due to mapping to flowlines.',
				url: resolve('/methods/critical-habitat'),
				...getEntries(CRITICAL_HABITAT)
			},
			{
				field: 'mainstemcriticalhabitatclass',
				title: 'Designated critical habitat on or near the upstream or downstream mainstem network',
				sort: false,
				help: 'Based on mapping designated critical habitat for Threatened and Endangered aquatic animal species to NHDPlusHR flowlines and then aggregating presence of any critical habitat in the upstream or downstream mainstem network.  This should be interpreted as a reasonable approximation of critical habitat but does not necessarily exactly match the designated legal bounds of critical habitat, due to mapping to flowlines.',
				url: resolve('/methods/critical-habitat'),
				...getEntries(CRITICAL_HABITAT)
			}
		]
	},
	{
		id: 'climate',
		title: 'Climate resilience',
		filters: [
			{
				field: 'percentresilientclass',
				title: 'Percent of upstream network in resilient watersheds',
				sort: false,
				help: "Resilient watersheds are those with above average or greater freshwater resilience within The Nature Conservancy's Freshwater Resilience dataset (v0.44).  Note: not available for Alaska, far southern Florida, Puerto Rico, or the U.S. Virgin Islands.",
				url: 'https://www.maps.tnc.org/resilientrivers/#/explore',
				...getEntries(PERCENT_RESILIENT)
			},
			{
				field: 'percentcoldclass',
				title: 'Percent of upstream network classified as coldwater habitat',
				sort: false,
				help: "Flowlines with potential coldwater habitat are derived from StreamCat (Hill et al. 2016) reference condition mean summer stream water temperature corresponding to the coldest and cold water categories (<18°C) extracted by TNC as part of TNC's Freshwater Resilience project, mapped from from NHD medium resolution flowlines to NHD high resolution flowlines for use in this tool.",
				url: resolve('/methods/coldwater-habitat'),
				...getEntries(PERCENT_COLD)
			}
		]
	},
	{
		id: 'hydropower',
		title: 'Hydropower characteristics',
		filters: [
			{
				field: 'fercregulated',
				title: 'Regulated by the Federal Energy Regulatory Commission?',
				help: 'Regulatory information is only available for a small number of dams.',
				hideMissingValues: true,
				...getEntries(FERC_REGULATED)
			},
			{
				field: 'licenseexpirationclass',
				title: 'How soon does the FERC operating license expire?',
				help: 'Based on the year of FERC license expiration, if known.',
				hideMissingValues: false,
				...getEntries(LICENSE_EXPIRATION)
			},
			{
				field: 'fedregulatoryagencygroup',
				title: 'Federal regulatory agency',
				help: 'Regulatory information is only available for a small number of dams.  Other agencies may also regulate the dam in addition to those listed above.',
				hideMissingValues: true,
				...getEntries(FEDREGULATORYAGENCYGROUP)
			}
		]
	},
	{
		id: 'regulatory',
		title: 'Regulatory & removal cost',
		filters: [
			{
				field: 'fercregulated',
				title: 'Regulated by the Federal Energy Regulatory Commission?',
				help: 'Regulatory information is only available for a small number of dams.',
				hideMissingValues: true,
				...getEntries(FERC_REGULATED)
			},
			{
				field: 'stateregulated',
				title: 'State regulated dam?',
				help: 'Regulatory information is only available for a small number of dams.',
				hideMissingValues: true,
				...getEntries(STATE_REGULATED)
			},
			{
				field: 'nrcsdam',
				title: 'NRCS flood control dam?',
				...getEntries(NRCSDAM, (v) => v > 0)
			},
			{
				field: 'waterright',
				title: 'Has an associated water right?',
				help: 'Water right information is only available for a small number of dams.',
				...getEntries(WATER_RIGHT)
			},
			{
				field: 'costclass',
				title: 'Estimated cost of dam removal',
				help: 'Estimated removal cost is modeled based on dam characteristics and is only available for a small number of dams.  Cost estimates are modeled outputs based on Jumani et al. (2026) and Duda et al. (2024), and are not intended to replace detailed engineering assessments. All values are in 2020 USD and should be appropriately adjusted for current inflation. Estimates reflect the mean modeled cost with 50% prediction ranges, and may be less reliable for structures exceeding 5 m in height due to limited data. Costs related to stakeholder consultations or litigation, if any, are not included in this model.',
				...getEntries(COST_CLASS)
			}
		]
	},
	{
		id: 'structure',
		title: 'General characteristics',
		filters: [
			{
				field: 'condition',
				title: 'Condition',
				sort: false,
				hideMissingValues: true,
				help: 'Condition information is only available for a small number of dams and road/stream crossings.  Not all data sources recorded this information.',
				...getEntries(CONDITION)
			},
			{
				field: 'haspassagefacilityclass',
				title: 'Does it have a fish passage facility?',
				sort: false,
				hideMissingValues: false,
				help: 'Fish passage facility information is only available for a small number of dams and road/stream crossings.  Not all data sources recorded this information.',
				...getEntries(HASPASSAGEFACILITY_CLASS)
			},
			{
				field: 'passagefacilityclass',
				title: 'Type of fish passage facility',
				sort: false,
				hideMissingValues: true,
				help: 'Fish passage facility information is only available for a small number of dams.  Not all data sources recorded this information.',
				...getEntries(PASSAGEFACILITY_CLASS)
			}
		]
	},
	{
		id: 'structure_dams',
		title: 'Dam characteristics',
		filters: [
			{
				field: 'heightclass',
				title: 'Dam height',
				help: 'Height information is only available for a small number of dams.  Not all data sources recorded this information.',
				...getEntries(HEIGHT)
			},
			{
				field: 'hazard',
				title: 'Hazard rating',
				help: 'Hazard rating information is only available for a small number of dams.  Not all data sources recorded this information.',
				...getEntries(HAZARD)
			},
			{
				field: 'emergencyactionplan',
				title: 'Has emergency action plan?',
				help: 'Emergency action plan information is derived from the National Inventory of Dams and is only available for a small number of dams.',
				...getEntries(EMERGENCY_ACTION_PLAN)
			},
			{
				field: 'purpose',
				title: 'Dam purpose',
				sort: false,
				hideMissingValues: true,
				help: 'Purpose information is only available for a small number of dams.  Not all data sources recorded this information.',
				...getEntries(PURPOSE)
			},
			{
				field: 'yearcompletedclass',
				title: 'Dam age',
				help: 'Dam age is based on year completed information that is only available for a small number of dams.  Not all data sources recorded this information.',
				...getEntries(YEARCOMPLETED)
			},
			{
				field: 'lowheaddam',
				title: 'Is it a lowhead dam?',
				sort: false,
				help: 'Lowhead dam status is only available for a small number of dams.  Not all data sources recorded this information.  Likely lowhead dams are those specifically marked as run-of-river dams with a height <= 15 ft.',
				...getEntries(LOWHEAD_DAM)
			}
		]
	},
	{
		id: 'structure_small_barriers',
		title: 'Road/stream crossing characteristics',
		filters: [
			{
				field: 'crossingtype',
				title: 'Crossing type',
				sort: false,
				...getEntries(CROSSING_TYPE, (v) => v <= 10)
			},
			{
				field: 'roadtype',
				title: 'Road type',
				sort: false,
				...getEntries(ROAD_TYPE)
			},
			{
				field: 'constriction',
				title: 'Type of constriction',
				...getEntries(CONSTRICTION)
			},
			{
				field: 'naccprotocol',
				title: 'Was it surveyed using a NACC protocol?',
				sort: false,
				hideMissingValues: false,
				...getEntries(NACC_PROTOCOL)
			},
			{
				field: 'yearsurveyedclass',
				title: 'Year surveyed',
				sort: false,
				hideMissingValues: false,
				...getEntries(YEAR_SURVEYED_BINS)
			},
			{
				field: 'resurveyed',
				title: 'Has the barrier been resurveyed?',
				sort: false,
				hideMissingValues: false,
				...getEntries(BOOLEAN_FIELD)
			}
		]
	},
	{
		id: 'network',
		title: 'Aquatic network characteristics',
		filters: [
			{
				field: 'streamorderclass',
				title: 'Stream order (NHD modified Strahler)',
				...getEntries(STREAMORDER)
			},
			{
				field: 'intermittent',
				title: 'Located on an intermittent / ephemeral stream',
				sort: false,
				help: 'Intermittent / ephemeral status is assigned in the underlying NHD data and is not consistently assigned for all stream reaches.  Non-intermittent reaches may have perennial flow or be assigned to a different stream reach type which precludes intermittent / ephemeral status.',
				...getEntries(INTERMITTENT)
			},
			{
				field: 'canal',
				title: 'Located on a canal or ditch',
				sort: false,
				help: 'Canal / ditch status is assigned in the underlying NHD data and is not necessarily assigned for all stream reaches.',
				...getEntries(CANAL)
			},
			{
				field: 'annualflowclass',
				title: 'Stream reach annual flow rate',
				sort: false,
				help: 'Annual flow rate is estimated at the downstream endpoint of the stream reach to which this barrier snapped and is not available for all reaches within the underlying NHD data.',
				...getEntries(ANNUAL_FLOW)
			},
			{
				field: 'waterbodysizeclass',
				title: 'Size of associated pond or lake',
				sort: false,
				help: 'Dams are associated with ponds or lakes extracted from NHD and the National Wetlands Inventory (NWI) if they spatially overlap; the associated pond or lake is not necessarily a result of an impoundment created by the dam.  Many small lakes and ponds are not present in NHD and NWI.',
				...getEntries(WATERBODY_SIZECLASS)
			},
			{
				field: 'unalteredwaterbodyclass',
				title: 'Total area of all unaltered lakes and ponds',
				sort: false,
				help: 'Based on all unaltered lakes and ponds that intersect any stream reach in the upstream functional network.  Waterbodies are derived from NHD, the National Wetlands Inventory (NWI), and state waterbody datasets (where available) and exclude any specifically marked by the data provider as altered and those that are associated with dams in this inventory.',
				...getEntries(UNALTERED_WATERBODY_CLASS)
			},
			{
				field: 'unalteredwetlandclass',
				title: 'Total area of all unaltered freshwater wetlands',
				sort: false,
				help: 'Based on all unaltered freshwater wetlands that intersect any stream reach in the upstream functional network.  Wetlands are derived from specific wetland types in the National Wetlands Inventory (freshwater scrub-shrub, freshwater forested, freshwater emergent) and NHD (swamp/marsh) and exclude any specifically marked by the data provider as altered.',
				...getEntries(UNALTERED_WETLAND_CLASS)
			},
			{
				field: 'mainstemimpairment',
				title: 'Water quality impairments in the upstream or downstream mainstem network',
				sort: false,
				help: 'Based on data derived from EPA ATTAINS water quality data within the upstream or downstream mainstem network.  Water quality data are assigned to NHD flowlines and may not perfectly align with aquatic networks used in this analysis, and thus should be treated as a reasonable approximation.',
				hideMissingValues: true,
				hideIfEmpty: true,
				isArray: true,
				labels: Object.values(EPA_CAUSE_CODES),
				values: Object.keys(EPA_CAUSE_CODES)
			},
			{
				field: 'mainstemupstreamimpairment',
				title: 'Water quality impairments in the upstream mainstem network',
				sort: false,
				help: 'Based on data derived from EPA ATTAINS water quality data within the upstream mainstem network.  Water quality data are assigned to NHD flowlines and may not perfectly align with aquatic networks used in this analysis, and thus should be treated as a reasonable approximation.',
				hideMissingValues: true,
				hideIfEmpty: true,
				isArray: true,
				labels: Object.values(EPA_CAUSE_CODES),
				values: Object.keys(EPA_CAUSE_CODES)
			},
			{
				field: 'mainstemdownstreamimpairment',
				title: 'Water quality impairments in the downstream mainstem network',
				sort: false,
				help: 'Based on data derived from EPA ATTAINS water quality data within the downstream mainstem network.  Water quality data are assigned to NHD flowlines and may not perfectly align with aquatic networks used in this analysis, and thus should be treated as a reasonable approximation.',
				hideMissingValues: true,
				hideIfEmpty: true,
				isArray: true,
				labels: Object.values(EPA_CAUSE_CODES),
				values: Object.keys(EPA_CAUSE_CODES)
			}
		]
	},
	{
		id: 'marine',
		title: 'Marine connectivity & diadromous species information',
		hasData: hasDiadromousData,
		filters: [
			{
				field: 'flowstoocean',
				title: 'On a network that flows to ocean',
				sort: false,
				help: 'Limited to networks that are known to connect to marine areas identified by NHD for NHD regions included in this tool, and may not be set correctly for networks that flow through other NHD regions not included in the analysis or outside the U.S. before connecting to marine areas.',
				...getEntries(BOOLEAN_FIELD)
			},
			{
				field: 'diadromoushabitat',
				title: 'Located on a reach with anadromous / catadromous species habitat',
				sort: false,
				help: 'Information on habitat of anadromous / catadromous species is quite limited, is compiled from multiple data sources, and may include a mix of current versus potential habitat for those species.',
				...getEntries(DIADROMOUS_HABITAT)
			},
			{
				field: 'downstreamoceanmilesclass',
				title: 'Miles downstream to the ocean',
				sort: false,
				help: 'This value is based on linear miles downstream along aquatic network to the ocean.  Note: distances close to the coast may not be accurate due to inaccuracies in how marine areas are identified with respect to the aquatic network downstream termination points.',
				...getEntries(DOWNSTREAM_OCEAN_MILES)
			},
			{
				field: 'downstreamoceanbarriersclass',
				title: 'Number of dams / surveyed road/stream crossings between this dam and the ocean',
				sort: false,
				help: 'This value is based on any dams or surveyed road/stream crossings that occur on the downstream path between this dam and the ocean.  Note: this does not include any road crossings that have not been evaluated for barrier severity.',
				...getEntries(DOWNSTREAM_OCEAN_SMALL_BARRIERS_DOMAIN)
			},
			{
				field: 'coastalhuc8',
				title: 'Within a coastal subbasin',
				sort: false,
				...getEntries(BOOLEAN_FIELD)
			}
		]
	},
	{
		id: 'ownership',
		title: 'Land and barrier ownership',
		filters: [
			{
				field: 'ownertype',
				title: 'Land ownership type',
				sort: false,
				hideMissingValues: true,
				help: 'This information is derived from the USFS ownership parcels dataset and Protected Areas Database (PAD-US v4.1) to highlight ownership types of particular importance to partners; it may include areas managed by but not owned by certain federal entities.  Note: this does not include most private land.',
				...getEntries(OWNERTYPE)
			},
			{
				field: 'barrierownertype',
				title: 'Barrier ownership type',
				sort: true,
				hideMissingValues: true,
				...getEntries(BARRIEROWNERTYPE)
			}
		]
	},

	{
		id: 'invasivespecies',
		title: 'Invasive species management',
		filters: [
			{
				field: 'invasivenetwork',
				title: 'Upstream of an invasive species barrier?',
				hideMissingValues: false,
				help: 'Includes all barriers that are upstream of a barrier identified as a beneficial to restricting the movement of invasive species.',
				...getEntries(INVASIVE_NETWORK)
			}
		]
	},

	{
		id: 'species',
		title: 'Presence of key species',
		filters: [
			{
				field: 'tesppclass',
				title: 'Number of federally-listed Threatened & Endangered Species',
				hideMissingValues: true,
				help: 'Based on occurrences of one or more federally- threatened or endangered aquatic species within the same subwatershed as the dam.  These species may or may not be impacted by this dam.  Information on these species is limited and comprehensive information has not been provided for all states at this time.',
				url: '/methods/sgcn/',
				...getEntries(RARESPP)
			},
			{
				field: 'statesgcnsppclass',
				title: 'Number of state-listed Species of Greatest Conservation Need',
				hideMissingValues: true,
				help: 'Based on occurrences within the same subwatershed as the dam.  These species may or may not be impacted by this dam.  Information on these species is limited and comprehensive information has not been provided for all states at this time.',
				url: '/methods/sgcn/',
				...getEntries(RARESPP)
			},
			{
				field: 'trout',
				title: 'Native trout present',
				help: 'Based on occurrences of Apache, brook, bull, cutthroat, Gila, lake, and redband trout species within the same subwatershed as the barrier.  These species may or may not be impacted by this barrier.  Brook trout habitat data are currently under development for Wisconsin and Iowa and may be incomplete.  Information on these species is limited and comprehensive information has not been provided for all states at this time.',
				sort: false,
				hideMissingValues: true,
				hideIfEmpty: true,
				isArray: true,
				labels: Object.values(TROUT),
				values: Object.keys(TROUT)
			},
			{
				field: 'salmonidesucount',
				title:
					'Number of salmon Evolutionarily Significant Units / Steelhead trout Discrete Population Segments',
				help: 'This information is based on the presence of salmon Evolutionarily Significant Units (ESU) or steelhead trout Discrete Population Segments (DPS) within the same watershed as the dam, as provided by NOAA at the subwatershed level. These species may or may not be impacted by this dam.',
				sort: false,
				hideMissingValues: false,
				hideIfEmpty: true,
				...getEntries(SALMONID_ESU_COUNT)
			},
			{
				field: 'salmonidesu',
				title:
					'Salmon Evolutionarily Significant Units / Steelhead trout Discrete Population Segments',
				help: 'This information is based on the presence of salmon Evolutionarily Significant Units (ESU) or steelhead trout Discrete Population Segments (DPS) within the same watershed as the dam, as provided by NOAA at the subwatershed level. These species may or may not be impacted by this dam.',
				sort: false,
				hideMissingValues: true,
				hideIfEmpty: true,
				isArray: true,
				labels: Object.values(SALMONID_ESU),
				values: Object.keys(SALMONID_ESU)
			}
		]
	},
	{
		id: 'speciesrichness',
		title: 'Modeled fish species richness',
		filters: [
			{
				field: 'migratoryfishrichnessclass',
				title: 'Number of migratory species modeled as present on this stream reach',
				help: 'Species richness is derived from migratory fish species included in the fluvial fish richness metrics for stream reaches across the conterminous U.S. dataset (Weiferich et al. 2026). Migratory species include potamodromous, catadromous, anadromous, diadromous, and amphidromous species as defined within the North American Freshwater Migratory Fish Database.  Metrics were mapped from NHD medium resolution flowlines to best matching NHD high resolution flowlines for use in this tool.  Many barriers occur on stream reaches not included in the source data, including flowlines within many lakes and reservoirs and high resolution flowlines that could not be matched to medium resolution source data.',
				sort: false,
				hideMissingValues: false,
				hideIfEmpty: true,
				url: resolve('/methods/modeled-fish-richness'),
				...getEntries(MIGRATORY_FISH_RICHNESS)
			},
			{
				field: 'sgcnfishrichnessclass',
				title: 'Number of state-listed SGCN species modeled as present on this stream reach',
				help: 'Species richness is derived from state-listed SGCN species included in the fluvial fish richness metrics for stream reaches across the conterminous U.S. dataset (Weiferich et al. 2026) and mapped from NHD medium resolution flowlines to best matching NHD high resolution flowlines for use in this tool. Metrics were mapped from NHD medium resolution flowlines to best matching NHD high resolution flowlines for use in this tool.  Many barriers occur on stream reaches not included in the source data, including flowlines within many lakes and reservoirs and high resolution flowlines that could not be matched to medium resolution source data.',
				sort: false,
				hideMissingValues: false,
				hideIfEmpty: true,
				url: resolve('/methods/modeled-fish-richness'),
				...getEntries(SGCN_FISH_RICHNESS)
			}
		]
	}
]
