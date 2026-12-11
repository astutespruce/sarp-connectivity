<script lang="ts">
	import { resolve } from '$app/paths'
	import { barrierTypeLabelSingular, EPA_CAUSE_CODES } from '#lib/config/constants.js'
	import type { BarrierTypePlural } from '#lib/config/types.js'
	import { formatNumber, formatPercent } from '#lib/util/format.js'
	import { cn } from '#lib/utils.js'

	const {
		barrierType,
		networkType,
		totalmainstemupstreammiles,
		perennialmainstemupstreammiles,
		alteredmainstemupstreammiles,
		unalteredmainstemupstreammiles,
		mainstemsizeclasses,
		freemainstemdownstreammiles,
		freeperennialmainstemdownstreammiles,
		freealteredmainstemdownstreammiles,
		freeunalteredmainstemdownstreammiles,
		mainstemupstreamimpairment,
		mainstemdownstreamimpairment,
		removed,
		flowstoocean,
		flowstogreatlakes,
		totaldownstreamdams,
		totaldownstreamsmallbarriers,
		totaldownstreamwaterfalls,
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

<section>
	<h2>Mainstem network information</h2>
	<div class="text-xs text-muted-foreground">
		Upstream mainstem networks include the stream reaches upstream that are the same stream order as
		the one associated with this barrier (excludes smaller tributaries) with at least 1 square mile
		of drainage area. Downstream mainstem networks are based on the linear flow direction through
		the same stream order to the next barrier downstream, a change in stream order, or the
		downstream-most point on the network.
	</div>

	<div
		class={cn(
			'grid sm:grid-cols-2 gap-4 mt-4 text-sm leading-snug sm:[&>div]:py-2 sm:[&>div+div]:border-l sm:[&>div+div]:border-l-grey-2 sm:[&>div+div]:pl-4',
			{
				'sm:grid-cols-3': totalmainstemupstreammiles > 0
			}
		)}
	>
		<div>
			<b>{formatNumber(mainstemGainMiles, 2, true)} total miles</b>
			{removed ? 'were' : 'could be'} gained by removing this
			{barrierTypeLabel} including
			<b>{formatNumber(perennialMainstemGainMiles, 2, true)} miles</b> of perennial reaches.
		</div>

		{#if totalmainstemupstreammiles > 0}
			<div>
				<b>
					{formatPercent(percentUnaltered)}% of the upstream mainstem network
				</b>
				is in unaltered stream reaches.
			</div>
		{/if}

		<div>
			<b>
				{mainstemsizeclasses} mainstem river size
				{mainstemsizeclasses === 1 ? 'class' : 'classes'}
			</b>
			{removed ? 'were' : 'could be'} gained by removing this
			{barrierTypeLabel}.
		</div>
	</div>

	<table cellpadding="0" cellspacing="0" class="mt-12">
		<thead>
			<tr>
				<th>Mainstem network metric</th>
				<th>upstream network</th>
				<th>downstream network</th>
			</tr>
		</thead>
		<tbody>
			<tr>
				<td>Total miles</td>
				<td class={cn({ 'font-bold': mainstemGainMilesSide === 'upstream' })}>
					{formatNumber(totalmainstemupstreammiles, 2, true)}
				</td>
				<td class={cn({ 'font-bold': mainstemGainMilesSide === 'downstream' })}>
					{formatNumber(freemainstemdownstreammiles, 2, true)}
				</td>
			</tr>

			<tr>
				<td>Perennial miles</td>
				<td class={cn({ 'font-bold': perennialMainstemGainMilesSide === 'upstream' })}>
					{formatNumber(perennialmainstemupstreammiles, 2, true)}
				</td>
				<td class={cn({ 'font-bold': perennialMainstemGainMilesSide === 'downstream' })}>
					{formatNumber(freeperennialmainstemdownstreammiles, 2, true)}
				</td>
			</tr>

			<tr>
				<td>Ephemeral / intermittent miles</td>
				<td>
					{formatNumber(intermittentmainstemupstreammiles, 2, true)}
				</td>
				<td>
					{formatNumber(freeintermittentmainstemdownstreammiles, 2, true)}
				</td>
			</tr>

			<tr>
				<td>Altered miles</td>
				<td>{formatNumber(alteredmainstemupstreammiles, 2, true)}</td>
				<td>
					{formatNumber(freealteredmainstemdownstreammiles, 2, true)}
				</td>
			</tr>

			<tr>
				<td>Unaltered miles</td>
				<td>{formatNumber(unalteredmainstemupstreammiles, 2, true)}</td>
				<td>
					{formatNumber(freeunalteredmainstemdownstreammiles, 2, true)}
				</td>
			</tr>
		</tbody>
	</table>

	<div class="text-xs text-muted-foreground mt-2">
		Note:
		{#if alwaysUseUpstream}
			upstream miles are used because the downstream network flows into the {flowstogreatlakes === 1
				? 'Great Lakes'
				: 'ocean'} and there are no barriers downstream. Statistics
		{:else}
			statistics
		{/if}

		are based on aquatic networks cut by
		{networkType === 'dams'
			? 'waterfalls and dams'
			: 'waterfalls, dams, and surveyed road/stream crossings'}{networkType === 'largefish_barriers'
			? ' based on their passability for large-bodied fish'
			: null}{networkType === 'smallfish_barriers'
			? ' based on their passability for small-bodied fish'
			: null}{removed
			? `, including any that were present at the time this
            ${barrierTypeLabel} was removed, with the exception of those directly
            upstream that were removed in the same year as this barrier.
            All barriers removed prior to 2000 or where the year they were removed
            was unknown were lumped together for this analysis`
			: null}.
	</div>

	{#if impairments && impairments.length > 0}
		<table cellpadding="0" cellspacing="0" class="mt-12">
			<thead>
				<tr>
					<th>Water quality impairments present</th>
					<th class="text-center">upstream network</th>
					<th class="text-center">downstream network</th>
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

		<div class="text-xs text-muted-foreground mt-2">
			Water quality impairments based on based on
			<a href="https://www.epa.gov/waterdata/attains" target="_blank" rel="external">
				EPA ATTAINS
			</a>
			water quality data within the mainstem network.
		</div>
	{/if}

	{#if criticalHabitat && criticalHabitat.length > 0}
		<table cellpadding="0" cellspacing="0" class="mt-12">
			<thead>
				<tr>
					<th>Critical habitat present</th>
					<th class="text-center">upstream network</th>
					<th class="text-center">downstream network</th>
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

		<div class="text-xs text-muted-foreground mt-2">
			Critical habitat is based on mapping designated critical habitat for Threatened and Endangered
			aquatic animal species to NHDPlusHR flowlines and then aggregating presence of any critical
			habitat in the upstream or downstream mainstem network. This should be interpreted as a
			reasonable approximation of critical habitat but does not necessarily exactly match the
			designated legal bounds of critical habitat, due to mapping to flowlines. See
			<a href={resolve('/methods/critical-habitat')}> methods </a> for more information.
		</div>
	{/if}

	<table cellpadding="0" cellspacing="0" class="mt-12">
		<thead>
			<tr>
				<th>Modeled fish species richness</th>
				<th>upstream network</th>
				<th>downstream network</th>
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
				<td>Max state-listed SGCN fish species present</td>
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

	<div class="text-xs text-muted-foreground mt-2">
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
		</a>. Richess metrics were mapped from NHD medium resolution flowlines to best matching NHD high
		resolution flowlines for use in this tool. The maximum richness is the highest number of modeled
		species present on any single one of the flowlines in the upstream or downstream mainstem; it is
		not a measure of the total number of modeled unique species present for the network. Many
		barriers occur on stream reaches not included in the source data, including flowlines within
		many lakes and reservoirs and high resolution flowlines that could not be matched to medium
		resolution source data. See
		<a href={resolve('/methods/modeled-fish-richness')}>methods</a> for more information.
	</div>
</section>
