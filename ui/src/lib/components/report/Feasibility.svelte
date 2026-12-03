<script lang="ts">
	import { RECON, FEASIBILITYCLASS } from '#lib/config/constants.js'
	const { recon, feasibilityclass, yearreconned } = $props()
</script>

<section>
	<h2>Feasibility & conservation benefit</h2>

	<div class="report-entries">
		<div>
			Feasibility: {FEASIBILITYCLASS[feasibilityclass as keyof typeof FEASIBILITYCLASS]}
			{#if yearreconned !== null && yearreconned !== 0}
				(reconned for social feasibility in {yearreconned})
			{/if}
		</div>

		{#if recon > 0}
			<div>Field recon notes: {RECON[recon as keyof typeof RECON]}</div>
		{/if}
	</div>
</section>
