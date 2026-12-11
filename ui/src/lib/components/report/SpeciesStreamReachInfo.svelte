<script lang="ts">
	import { resolve } from '$app/paths'
	import { barrierTypeLabelSingular } from '#lib/config/constants.js'
	import type { BarrierTypePlural } from '#lib/config/types.js'
	import { formatList } from '#lib/util/format.js'
	import { cn } from '#lib/utils.js'

	const {
		barrierType,
		criticalhabitat = null,
		migratoryfishrichness = -1,
		sgcnfishrichness = -1,
		diadromoushabitat
	} = $props()

	const allMissing = $derived(migratoryfishrichness === -1 && sgcnfishrichness === -1)
	const allAbsent = $derived(migratoryfishrichness === 0 && sgcnfishrichness === 0)

	const { present, missing } = $derived.by(() => {
		const presentSpp: string[] = []
		const missingSpp: string[] = []
		if (migratoryfishrichness >= 0) {
			presentSpp.push(`${migratoryfishrichness} migratory`)
		} else {
			missingSpp.push('migratory')
		}

		if (sgcnfishrichness >= 0) {
			presentSpp.push(`${sgcnfishrichness} state-listed SGCN`)
		} else {
			missingSpp.push('state-listed SGCN')
		}

		return {
			present: formatList(presentSpp),
			missing: formatList(missingSpp)
		}
	})
</script>

<section>
	<h2>Species information for this stream reach</h2>

	{#if criticalhabitat}
		<div class="mb-12 text-sm">
			Critical habitat on or near this stream reach: {criticalhabitat}
			<div class="text-xs text-muted-foreground mt-2">
				Identified based on mapping designated critical habitat for Threatened and Endangered
				aquatic animal species to NHDPlusHR flowlines. This should be interpreted as a reasonable
				approximation of critical habitat but does not necessarily exactly match the designated
				legal bounds of critical habitat, due to mapping to flowlines. See
				<a href={resolve('/methods/critical-habitat')}> methods </a> for more information.
			</div>
		</div>
	{/if}

	<div class={cn('text-sm', { 'text-muted-foreground italic': allMissing })}>
		{#if allMissing}
			No modeled migratory or state-listed SGCN fish species richness data available for this stream
			reach.
		{:else if allAbsent}
			No modeled migratory or state-listed SGCN fish species present at this stream reach.
		{:else}
			{#if present}
				{present} modeled species present.
			{/if}

			{#if missing}
				No data available for {missing} modeled species at this stream reach.
			{/if}
		{/if}
	</div>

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
		</a>. Metrics were mapped from NHD medium resolution flowlines to best matching NHD high
		resolution flowlines for use in this tool. Many barriers occur on stream reaches not included in
		the source data, including flowlines within many lakes and reservoirs and high resolution
		flowlines that could not be matched to medium resolution source data. See
		<a href={resolve('/methods/modeled-fish-richness')}>methods</a> for more information.
	</div>

	{#if diadromoushabitat === 1}
		<div class="text-sm mt-12">
			This {barrierTypeLabelSingular[barrierType as BarrierTypePlural]} is located on a reach with anadromous
			/ catadromous species habitat.
		</div>

		<div class="text-xs text-muted-foreground mt-2">See section below for data source details.</div>
	{/if}
</section>
