<script lang="ts">
	import { formatNumber } from '#lib/util/format.js'

	const { habitat } = $props()
</script>

<section>
	<h2>Species habitat information for this functional network</h2>

	<table cellpadding="0" cellspacing="0" class="mt-4">
		<thead>
			<tr>
				<th>Species or group</th>
				<th class="max-w-48">upstream miles</th>
				<th class="max-w-48">
					downstream miles
					<div class="text-xs text-muted-foreground font-normal">free-flowing miles only</div>
				</th>
			</tr>
		</thead>
		<tbody>
			{#each habitat as species (species.id)}
				<tr>
					<td>
						{species.label}
						{#if species.limit}
							<div class="text-xs text-muted-foreground">
								Data are known to be limited to {species.limit}.
							</div>
						{/if}
					</td>

					<td>
						{species.upstreammiles > 0 && species.upstreammiles < 0.1
							? '<0.1'
							: formatNumber(species.upstreammiles)}
					</td>
					<td>
						{species.downstreammiles > 0 && species.downstreammiles < 0.1
							? '<0.1'
							: formatNumber(species.downstreammiles)}
					</td>
				</tr>
			{/each}
		</tbody>
	</table>
</section>
