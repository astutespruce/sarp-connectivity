<script lang="ts">
	import { resolve } from '$app/paths'
	import { barrierTypeLabelSingular, EPA_CAUSE_CODES } from '#lib/config/constants.js'
	import type { BarrierTypePlural } from '#lib/config/types.js'
	import { formatNumber, formatPercent } from '#lib/util/format.js'
	import { InfoTooltip } from '#lib/components/tooltip/index.js'
	import { ExpandableParagraph } from '#lib/components/text/index.js'
	import { cn } from '#lib/utils.js'
	import Entry from './Entry.svelte'

	const {
		barrierType,
		networkType,
		totalmainstemupstreammiles = 0,
		perennialmainstemupstreammiles = 0,
		alteredmainstemupstreammiles = 0,
		unalteredmainstemupstreammiles = 0,
		freemainstemdownstreammiles = 0,
		freeperennialmainstemdownstreammiles = 0,
		freealteredmainstemdownstreammiles = 0,
		freeunalteredmainstemdownstreammiles = 0,
		mainstemupstreamimpairment = null,
		mainstemdownstreamimpairment = null,
		mainstemsizeclasses = 0,
		removed = 0,
		flowstoocean = 0,
		flowstogreatlakes = 0,
		totaldownstreamdams = 0,
		totaldownstreamsmallbarriers = 0,
		totaldownstreamwaterfalls = 0,
		mainstemupstreamcriticalhabitat = '',
		mainstemdownstreamcriticalhabitat = '',
		maxmainstemupstreammigratoryfishrichness = -1,
		maxmainstemdownstreammigratoryfishrichness = -1,
		maxmainstemupstreamsgcnfishrichness = -1,
		maxmainstemdownstreamsgcnfishrichness = -1
	} = $props()

	const barrierTypeLabel = $derived(barrierTypeLabelSingular[barrierType as BarrierTypePlural])

	const totaldownstreambarriers = $derived(
		networkType === 'dams'
			? totaldownstreamdams + totaldownstreamwaterfalls
			: totaldownstreamdams + totaldownstreamwaterfalls + totaldownstreamsmallbarriers
	)

	const alwaysUseUpstream = $derived(
		(flowstoocean === 1 || flowstogreatlakes === 1) && totaldownstreambarriers === 0
	)

	const mainstemGainMiles = $derived(
		Math.min(totalmainstemupstreammiles, freemainstemdownstreammiles)
	)

	const mainstemGainMilesSide = $derived(
		alwaysUseUpstream || mainstemGainMiles === totalmainstemupstreammiles
			? 'upstream'
			: 'downstream'
	)

	const perennialMainstemGainMiles = $derived(
		Math.min(perennialmainstemupstreammiles, freeperennialmainstemdownstreammiles)
	)

	const perennialMainstemGainMilesSide = $derived(
		alwaysUseUpstream || perennialMainstemGainMiles === perennialmainstemupstreammiles
			? 'upstream'
			: 'downstream'
	)

	const intermittentmainstemupstreammiles = $derived(
		totalmainstemupstreammiles - perennialmainstemupstreammiles
	)

	const freeintermittentmainstemdownstreammiles = $derived(
		freemainstemdownstreammiles - freeperennialmainstemdownstreammiles
	)

	const percentUnaltered = $derived(
		totalmainstemupstreammiles
			? (100 * unalteredmainstemupstreammiles) / totalmainstemupstreammiles
			: 0
	)

	const networkStatsNote = $derived.by(() => {
		let note = `Statistics are based on aquatic networks cut by ${networkType === 'dams' ? 'waterfalls and dams' : 'waterfalls, dams, and surveyed road/stream crossings'}`
		if (networkType === 'largefish_barriers') {
			note += ' based on their passability for large-bodied fish'
		} else if (networkType === 'smallfish_barriers') {
			note += ' based on their passability for small-bodied fish'
		}
		if (removed) {
			note += `, including any that were present at the time this
                ${barrierTypeLabel} was removed, with the exception of those
                directly upstream that were removed in the same year as this barrier.
                All barriers removed prior to 2000 or where the year they were
                removed was unknown were lumped together for this analysis`
		}
		return (note += '.')
	})

	const impairments = $derived.by(() => {
		if (!(mainstemupstreamimpairment || mainstemdownstreamimpairment)) {
			return null
		}

		const upstreamImpairmentsPresent = new Set(
			mainstemupstreamimpairment.split(',').filter((impairment: string) => !!impairment)
		)
		const downstreamImpairmentsPresent = new Set(
			mainstemdownstreamimpairment.split(',').filter((impairment: string) => !!impairment)
		)
		const impairmentsPresent = new Set([
			...upstreamImpairmentsPresent,
			...downstreamImpairmentsPresent
		])

		return [...impairmentsPresent].toSorted().map((code) => ({
			label: EPA_CAUSE_CODES[code as keyof typeof EPA_CAUSE_CODES],
			upstream: upstreamImpairmentsPresent.has(code),
			downstream: downstreamImpairmentsPresent.has(code)
		}))
	})

	const criticalHabitat = $derived.by(() => {
		if (!(mainstemupstreamcriticalhabitat || mainstemdownstreamcriticalhabitat)) {
			return null
		}

		const upstreamHabPresent = new Set(
			mainstemupstreamcriticalhabitat
				.split(',')
				.map((species: string) => species.trim())
				.filter((species) => !!species)
		)
		const downstreamHabPresent = new Set(
			mainstemdownstreamcriticalhabitat
				.split(',')
				.map((species: string) => species.trim())
				.filter((species) => !!species)
		)
		const habPresent = new Set([...upstreamHabPresent, ...downstreamHabPresent])

		return [...habPresent].toSorted().map((species) => ({
			label: species,
			upstream: upstreamHabPresent.has(species),
			downstream: downstreamHabPresent.has(species)
		}))
	})
</script>

<ExpandableParagraph
	snippet="Upstream mainstem networks include the stream reaches upstream that are..."
	class="text-xs text-muted-foreground mt-2 mb-4 mx-2"
>
	Upstream mainstem networks include the stream reaches upstream that are the same stream order as
	the one associated with this barrier (excludes smaller tributaries) with at least 1 square mile of
	drainage area. Downstream mainstem networks are based on the linear flow direction through the
	same stream order to the next barrier downstream, a change in stream order, or the downstream-most
	point on that network.
</ExpandableParagraph>

<table>
	<thead>
		<tr>
			<th class="w-44">Network metric</th>
			<th>Upstream</th>
			<th>
				Downstream
				<div class="text-xs text-muted-foreground">free-flowing miles only</div>
			</th>
		</tr>
	</thead>
	<tbody>
		<tr>
			<td>
				<InfoTooltip title="Total miles">
					Total mainstem miles upstream is the sum of all river and stream lengths in contiguous
					stream reaches of the same stream order order as this
					{barrierTypeLabel} and with drainage area ≥ 1 square mile.
					<br />
					<br />
					Total mainstem miles downstream is the sum of all river and stream lengths in the linear flow
					direction network immediately downstream of this network extending to the next barrier downstream
					or downstream-most point of the network, excluding all lengths within altered waterbodies.
				</InfoTooltip>
			</td>
			<td class={cn({ 'font-bold': mainstemGainMilesSide === 'upstream' })}>
				{formatNumber(totalmainstemupstreammiles, 2, true)}
			</td>
			<td class={cn({ 'font-bold': mainstemGainMilesSide === 'downstream' })}>
				{formatNumber(freemainstemdownstreammiles, 2, true)}
			</td>
		</tr>

		<tr>
			<td>
				<InfoTooltip title="Perennial miles">
					Total perennial mainstem miles upstream is the sum of all perennial reach lengths in the
					upstream mainstem network. Perennial reaches are all those that are not specifically
					identified as ephemeral or intermittent. Perennial reaches are not necessarily contiguous.
					<br />
					<br />
					Total perennial miles downstream is the sum of all perennial reach lengths in the linear flow
					direction network immediately downstream of this network, excluding all lengths within altered
					waterbodies.
				</InfoTooltip>
			</td>
			<td class={cn({ 'font-bold': perennialMainstemGainMilesSide === 'upstream' })}>
				{formatNumber(perennialmainstemupstreammiles, 2, true)}
			</td>
			<td class={cn({ 'font-bold': perennialMainstemGainMilesSide === 'downstream' })}>
				{formatNumber(freeperennialmainstemdownstreammiles, 2, true)}
			</td>
		</tr>

		<tr>
			<td>
				<InfoTooltip title="Ephemeral / intermittent miles">
					Total ephemeral and intermittent mainstem miles upstream is the sum of all ephemeral and
					intermittent reach lengths in the upstream mainstem network.
					<br />
					<br />
					Total ephemeral and intermittent miles downstream is the sum of all ephemeral and intermittent
					reach lengths in the downstream mainstem network in the linear flow direction immediately downstream
					of this network, excluding all lengths within altered waterbodies.
				</InfoTooltip>
			</td>
			<td>
				{formatNumber(intermittentmainstemupstreammiles, 2, true)}
			</td>
			<td>
				{formatNumber(freeintermittentmainstemdownstreammiles, 2, true)}
			</td>
		</tr>

		<tr>
			<td>
				<InfoTooltip title="Altered miles">
					Total altered mainstem miles upstream is the sum of all reach lengths specifically
					identified as altered (canal / ditch, within reservoir, or other channel alteration)
					within the upstream mainstem network.
					<br />
					<br />
					Total altered miles downstream is the sum of all altered reach lengths in the downstream mainstem
					network in the linear flow direction immediately downstream of this network, excluding all
					lengths within altered waterbodies.
				</InfoTooltip>
			</td>
			<td>{formatNumber(alteredmainstemupstreammiles, 2, true)}</td>
			<td>
				{formatNumber(freealteredmainstemdownstreammiles, 2, true)}
			</td>
		</tr>

		<tr>
			<td>
				<InfoTooltip title="Unaltered miles">
					Total unaltered mainstem miles upstream is the sum of all reach lengths not specifically
					identified as altered (canal / ditch, within reservoir, or other channel alteration)
					within the upstream mainstem network.
					<br />
					<br />
					Total unaltered miles downstream is the sum of all unaltered reach lengths in the downstream
					mainstem network in the linear flow direction immediately downstream of this network, excluding
					all lengths within altered waterbodies.
				</InfoTooltip>
			</td>
			<td>{formatNumber(unalteredmainstemupstreammiles, 2, true)}</td>
			<td>
				{formatNumber(freeunalteredmainstemdownstreammiles, 2, true)}
			</td>
		</tr>

		{#if barrierType !== 'waterfalls'}
			<tr class="border-t-2 border-t-grey-4">
				<td>
					<InfoTooltip title="Total mainstem miles gained">
						The total mainstem miles that
						{removed ? 'were' : 'could be'} gained by removing this barrier is the lesser of the upstream
						mainstem network miles or free-flowing downstream mainstem network miles.
					</InfoTooltip>
				</td>
				<td class={cn('invisible', { 'visible font-bold': mainstemGainMilesSide === 'upstream' })}>
					{formatNumber(totalmainstemupstreammiles, 2, true)}{#if alwaysUseUpstream}<sup>
							*
						</sup>{/if}
				</td>
				<td
					class={cn('invisible', { 'visible font-bold': mainstemGainMilesSide === 'downstream' })}
				>
					{formatNumber(freemainstemdownstreammiles, 2, true)}
				</td>
			</tr>

			<tr>
				<td>
					<InfoTooltip title="Perennial mainstem miles gained">
						The total perennial mainstem miles that
						{removed ? 'were' : 'could be'} gained by removing this barrier is the lesser of the upstream
						perennial mainstem network miles or free-flowing downstream mainstem network perennial miles.
					</InfoTooltip>
				</td>
				<td
					class={cn('invisible', {
						'visible font-bold': perennialMainstemGainMilesSide === 'upstream'
					})}
				>
					{formatNumber(perennialmainstemupstreammiles, 2, true)}{#if alwaysUseUpstream}<sup>
							*
						</sup>{/if}
				</td>
				<td
					class={cn('invisible', {
						'visible font-bold': perennialMainstemGainMilesSide === 'downstream'
					})}
				>
					{formatNumber(freeperennialmainstemdownstreammiles, 2, true)}
				</td>
			</tr>
		{/if}
	</tbody>
</table>

<div class="text-xs text-muted-foreground mt-4 mx-2">
	{#if barrierType !== 'waterfalls' && alwaysUseUpstream}
		<sup>*</sup>Upstream miles are used because the downstream network flows into the {flowstogreatlakes ===
		1
			? 'Great Lakes'
			: 'ocean'}
		and there are no barriers downstream.
		<br />
		<br />
	{/if}

	{networkStatsNote}
</div>

{#if mainstemupstreamcriticalhabitat || mainstemdownstreamcriticalhabitat}
	<table cellpadding="0" cellspacing="0" class="mt-12">
		<thead>
			<tr>
				<th>Critical habitat present</th>
				<th class="text-center">upstream</th>
				<th class="text-center">downstream</th>
			</tr>
		</thead>
		<tbody>
			{#each criticalHabitat as { label, upstream, downstream } (label)}
				<tr>
					<td>{label}</td>
					<td class={cn('text-center', { 'text-muted-foreground/50': !upstream })}>
						{#if upstream}
							x
						{:else}
							-
						{/if}
					</td>
					<td class={cn('text-center', { 'text-muted-foreground/50': !downstream })}>
						{#if downstream}
							x
						{:else}
							-
						{/if}
					</td>
				</tr>
			{/each}
		</tbody>
	</table>

	<ExpandableParagraph
		snippet="Identified based on mapping designated critical habitat to NHDPlusHR flowlines..."
		class="text-xs text-muted-foreground mt-2 mx-2"
	>
		Identified based on mapping designated critical habitat for Threatened and Endangered aquatic
		animal species to NHDPlusHR flowlines and then aggregating presence of any critical habitat in
		the upstream or downstream mainstem network. This should be interpreted as a reasonable
		approximation of critical habitat but does not necessarily exactly match the designated legal
		bounds of critical habitat, due to mapping to flowlines. See
		<a href={resolve('/methods/critical-habitat')} target="_blank"> methods </a> for more information.
	</ExpandableParagraph>
{/if}

<table cellpadding="0" cellspacing="0" class="mt-12">
	<thead>
		<tr>
			<th>Modeled fish species richness</th>
			<th>upstream</th>
			<th>downstream</th>
		</tr>
	</thead>
	<tbody>
		<tr>
			<td>Max migratory species present</td>
			<td>
				{#if maxmainstemupstreammigratoryfishrichness >= 0}
					{maxmainstemupstreammigratoryfishrichness}
				{:else}
					<span class="text-xs text-muted-foreground"> no data available </span>
				{/if}
			</td>
			<td>
				{#if maxmainstemdownstreammigratoryfishrichness >= 0}
					{maxmainstemdownstreammigratoryfishrichness}
				{:else}
					<span class="text-xs text-muted-foreground"> no data available </span>
				{/if}
			</td>
		</tr>
		<tr>
			<td>Max state-listed SGCN species present</td>
			<td>
				{#if maxmainstemupstreamsgcnfishrichness >= 0}
					{maxmainstemupstreamsgcnfishrichness}
				{:else}
					<span class="text-xs text-muted-foreground"> no data available </span>
				{/if}
			</td>
			<td>
				{#if maxmainstemdownstreamsgcnfishrichness >= 0}
					{maxmainstemdownstreamsgcnfishrichness}
				{:else}
					<span class="text-xs text-muted-foreground"> no data available </span>
				{/if}
			</td>
		</tr>
	</tbody>
</table>

<ExpandableParagraph
	snippet="Species richness is derived from modeled species presence assigned to NHDPlusHR flowlines..."
	class="text-xs text-muted-foreground mt-2 mx-2"
>
	Species richness is derived from fluvial fish richness metrics for stream reaches across the
	conterminous U.S. (Weiferich et al. 2026) for migratory and state-listed SGCN species out of the
	415 total species modeled. Migratory species include potamodromous, catadromous, anadromous,
	diadromous, and amphidromous species as defined within the
	<a
		href="https://www.sciencebase.gov/catalog/item/619d2dbcd34eb622f6951e8a"
		target="_blank"
		rel="external"
	>
		North American Freshwater Migratory Fish Database
	</a>. Metrics were mapped from NHD medium resolution flowlines to best matching NHD high
	resolution flowlines for use in this tool. Many barriers occur on stream reaches not included in
	the source data, including flowlines within many lakes and reservoirs and high resolution
	flowlines that could not be matched to medium resolution source data. See
	<a href={resolve('/methods/modeled-fish-richness')} target="_blank">methods</a> for more information.
</ExpandableParagraph>

{#if impairments && impairments.length > 0}
	<table cellpadding="0" cellspacing="0" class="mt-12">
		<thead>
			<tr>
				<th>Water quality impairments present</th>
				<th class="text-center">upstream</th>
				<th class="text-center">downstream</th>
			</tr>
		</thead>
		<tbody>
			{#each impairments as { label, upstream, downstream } (label)}
				<tr>
					<td>{label}</td>
					<td class={cn('text-center', { 'text-muted-foreground/50': !upstream })}>
						{#if upstream}
							x
						{:else}
							-
						{/if}
					</td>
					<td class={cn('text-center', { 'text-muted-foreground/50': !downstream })}>
						{#if downstream}
							x
						{:else}
							-
						{/if}
					</td>
				</tr>
			{/each}
		</tbody>
	</table>

	<div class="text-xs text-muted-foreground mt-2 mx-2">
		Water quality impairments based on based on
		<a href="https://www.epa.gov/waterdata/attains" target="_blank" rel="external"> EPA ATTAINS </a>
		water quality data within the mainstem network.
	</div>
{/if}

{#if totalmainstemupstreammiles}
	<div class="mt-12">
		<Entry label="Percent of the upstream network in unaltered stream channels">
			<b>{formatPercent(percentUnaltered)}%</b>
		</Entry>

		<Entry
			label={barrierType === 'waterfalls'
				? 'Number of mainstem size classes upstream'
				: `Number of mainstem size classes that ${
						removed ? 'were' : 'could be'
					} gained by removing this barrier`}
		>
			<div class={cn({ 'font-bold': mainstemsizeclasses > 0 })}>
				{mainstemsizeclasses}
			</div>
		</Entry>
	</div>
{/if}
