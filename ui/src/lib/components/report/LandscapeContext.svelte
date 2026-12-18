<script lang="ts">
	import {
		FISH_HABITAT_PARTNERSHIPS,
		STATES,
		COLDWATER_STATUS,
		TNC_RESILIENCE,
		TU_BROOK_TROUT_PORTFOLIO
	} from '#lib/config/constants.js'

	const {
		brooktroutportfolio,
		cold,
		congressionaldistrict,
		ejtract,
		ejtribal,
		fishhabitatpartnership,
		nativeterritories,
		resilience,
		township = null
	} = $props()
</script>

<section>
	<h2>Landscape context</h2>

	<div class="report-entries">
		{#if resilience}
			<div>
				Freshwater resilience: {TNC_RESILIENCE[resilience as keyof typeof TNC_RESILIENCE]}
				<div class="text-xs text-muted-foreground leading-tight mt-1">
					based on the The Nature Conservancy&apos;s freshwater resilience category of the watershed
					where this barrier occurs (v0.44).
				</div>
			</div>
		{/if}

		{#if cold}
			<div>
				{COLDWATER_STATUS[cold as keyof typeof COLDWATER_STATUS]}
				<div class="text-xs text-muted-foreground leading-tight mt-1">
					Based on potential coldwater habitat derived from StreamCat (Hill et al. 2016) reference
					condition mean summer stream water temperature corresponding to the coldest and cold water
					categories (&lt;18°C) extracted by TNC as part of TNC's Freshwater Resilience project, and
					mapped from NHD medium resolution to high resolution flowlines for use in this tool. Due
					to the methods, this underestimates coldwater habitat because NHD high resolution
					flowlines in landscape areas with coldwater habitat were not necessarily included in the
					medium resolution flowlines provided by StreamCat and thus not mapped as coldwater habitat
					here.
				</div>
			</div>
		{/if}

		{#if brooktroutportfolio}
			Eastern brook trout conservation portfolio:
			{TU_BROOK_TROUT_PORTFOLIO[brooktroutportfolio as keyof typeof TU_BROOK_TROUT_PORTFOLIO]}
			<div class="text-xs text-muted-foreground leading-tight mt-1">
				based on the
				<a
					href="https://www.tu.org/science/conservation-planning-and-assessment/conservation-portfolio/"
					target="_blank"
					rel="external"
				>
					brook trout conservation portfolio
				</a>
				category of the watershed where this barrier occurs, as identified by Trout Unlimited (7/4/2022).
			</div>
		{/if}

		{#if ejtract || ejtribal}
			<div>
				Climate and environmental justice:
				{ejtract ? 'within a disadvantaged census tract' : null}
				{ejtract && ejtribal ? ', ' : null}
				{ejtribal ? 'within a tribal community' : null}
			</div>
		{/if}

		{#if nativeterritories}
			<div>
				Within the following native territories: {nativeterritories}
				<div class="text-xs text-muted-foreground leading-tight mt-1">
					based on data provided by
					<a href="https://native-land.ca/"> Native Land Digital </a>.
				</div>
			</div>
		{/if}

		{#if township}
			<div>Township: {township}</div>
		{/if}

		{#if congressionaldistrict}
			<div>
				Congressional district (119th congress):
				{STATES[congressionaldistrict.slice(0, 2) as keyof typeof STATES]} Congressional District
				{congressionaldistrict.slice(2)}
			</div>
		{/if}

		{#if fishhabitatpartnership}
			<div>
				Fish Habitat Partnerships working in this area:
				{#each fishhabitatpartnership.split(',') as fhp, i (fhp)}
					{#if i > 0}
						,
					{/if}
					<a
						href={FISH_HABITAT_PARTNERSHIPS[fhp as keyof typeof FISH_HABITAT_PARTNERSHIPS].url}
						target="_blank"
						rel="external"
					>
						{FISH_HABITAT_PARTNERSHIPS[fhp as keyof typeof FISH_HABITAT_PARTNERSHIPS].name}
					</a>
				{/each}
			</div>
		{/if}
	</div>
</section>
